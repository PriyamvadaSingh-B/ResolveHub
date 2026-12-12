"""ResolveHub: a small role-based IT service desk, with SQLite or MySQL."""
import os, secrets, hashlib, hmac
from datetime import datetime, timedelta, timezone
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine, String, Integer, Text, DateTime, ForeignKey, select, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

ROOT = Path(__file__).resolve().parent
PRIORITIES = {'Critical': 4, 'High': 8, 'Medium': 24, 'Low': 48}
STATUSES = ['Open', 'In progress', 'Resolved']
CATEGORIES = ['Network', 'Hardware', 'Software', 'Access', 'Other']

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 310000).hex()
    return f'{salt}${digest}'

def verify(password, stored):
    return hmac.compare_digest(password_hash(password, stored.split('$')[0]), stored)

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    password: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
class Ticket(Base):
    __tablename__ = 'tickets'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(30))
    priority: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
class Activity(Base):
    __tablename__ = 'activity'
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey('tickets.id'), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)

def priority_for(title, description):
    words = (title+' '+description).lower()
    if any(k in words for k in ('outage','data loss','security breach','ransomware')): return 'Critical'
    if any(k in words for k in ('cannot login','blocked','vpn','unavailable','crash')): return 'High'
    if any(k in words for k in ('request','installation','how to')): return 'Low'
    return 'Medium'

def sla(t, at=None):
    at = at or now()
    if t.resolved_at: return 'Breached' if t.resolved_at > t.due_at else 'Met'
    return 'Overdue' if at > t.due_at else 'On track'

def serialize(t):
    return dict(id=t.id,title=t.title,description=t.description,category=t.category,priority=t.priority,status=t.status,owner_id=t.owner_id,assignee_id=t.assignee_id,created_at=t.created_at.isoformat()+'Z',due_at=t.due_at.isoformat()+'Z',sla=sla(t))

def seed(db, admin_password, employee_password):
    if db.scalar(select(User.id).limit(1)) is not None: return
    a=User(name='IT Administrator',email='admin@example.com',role='admin',password=password_hash(admin_password))
    e=User(name='Demo Employee',email='employee@example.com',role='employee',password=password_hash(employee_password))
    db.add_all([a,e]); db.flush()
    examples=[('VPN connection unavailable','Network','High','In progress',2),('Laptop display flickering','Hardware','Medium','Open',3),('Email service outage','Software','Critical','Open',6),('Request access to shared folder','Access','Low','Resolved',24),('Software installation request','Software','Low','Open',5),('Unable to print invoices','Hardware','Medium','Resolved',30)]
    for title,cat,p,status,age in examples:
        created=now()-timedelta(hours=age)
        t=Ticket(title=title,description='Synthetic demonstration ticket: '+title,category=cat,priority=p,status=status,owner_id=e.id,assignee_id=a.id if status!='Open' else None,created_at=created,due_at=created+timedelta(hours=PRIORITIES[p]),resolved_at=created+timedelta(hours=2) if status=='Resolved' else None)
        db.add(t); db.flush(); db.add(Activity(ticket_id=t.id,actor_id=e.id,message='Ticket created',created_at=created))
    db.commit()

def create_app(database_url=None, testing=False):
    url=database_url or os.getenv('DATABASE_URL') or 'sqlite:///'+str(ROOT/'resolvehub.db')
    engine=create_engine(url,pool_pre_ping=True,connect_args={'check_same_thread':False} if url.startswith('sqlite') else {})
    if url.startswith('sqlite'):
        @event.listens_for(engine,'connect')
        def fk(conn, _): conn.execute('PRAGMA foreign_keys=ON')
    demo=os.getenv('DEMO_MODE','1')=='1' or testing
    secret=os.getenv('SESSION_SECRET') or (secrets.token_hex(32) if demo else None)
    ap=os.getenv('ADMIN_PASSWORD','AdminDemo!123' if demo else '')
    ep=os.getenv('EMPLOYEE_PASSWORD','EmployeeDemo!123' if demo else '')
    if not demo and (not secret or min(len(ap),len(ep))<12): raise RuntimeError('Configure SESSION_SECRET and both passwords (12+ characters).')
    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        with Session(engine) as db: seed(db,ap,ep)
        yield
        engine.dispose()
    app=FastAPI(title='ResolveHub', lifespan=lifespan)
    app.add_middleware(SessionMiddleware,secret_key=secret,https_only=os.getenv('COOKIE_SECURE','0')=='1',same_site='lax')
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
    templates=Jinja2Templates(directory=ROOT/'templates')
    def user(request,db):
        uid=request.session.get('uid')
        return db.get(User,uid) if uid else None
    def require(request,db,admin=False):
        u=user(request,db)
        if not u: raise HTTPException(401,'Sign in first')
        if admin and u.role!='admin': raise HTTPException(403,'Admin access required')
        return u
    def csrf(request, token):
        if not token or not hmac.compare_digest(token,request.session.get('csrf','')): raise HTTPException(403,'Invalid form token')
    def context(request,**kwargs):
        if 'csrf' not in request.session: request.session['csrf']=secrets.token_hex(32)
        return dict(request=request,csrf=request.session['csrf'],demo=demo,**kwargs)
    def tickets_for(db,u):
        q=select(Ticket).order_by(Ticket.created_at.desc(),Ticket.id.desc())
        return q if u.role=='admin' else q.where(Ticket.owner_id==u.id)
    def accessible(db,u,tid):
        t=db.get(Ticket,tid)
        if not t or (u.role!='admin' and t.owner_id!=u.id): raise HTTPException(404,'Ticket not found')
        return t
    def redirect(path): return RedirectResponse(path,status_code=303)
    @app.get('/health')
    def health():
        with Session(engine) as db: db.execute(select(1))
        return {'status':'ok'}
    @app.get('/login',response_class=HTMLResponse)
    def login_page(request:Request): return templates.TemplateResponse(request,'login.html',context(request,error=None))
    @app.post('/login')
    def login(request:Request,email:str=Form(...),password:str=Form(...),token:str=Form(...)):
        csrf(request,token)
        with Session(engine) as db:
            u=db.scalar(select(User).where(User.email==email.strip().lower()))
            if not u or not verify(password,u.password): return templates.TemplateResponse(request,'login.html',context(request,error='Incorrect email or password.'),status_code=401)
            request.session.clear(); request.session['uid']=u.id; request.session['csrf']=secrets.token_hex(32)
        return redirect('/')
    @app.post('/logout')
    def logout(request:Request,token:str=Form(...)):
        csrf(request,token); request.session.clear(); return redirect('/login')
    @app.get('/',response_class=HTMLResponse)
    def dashboard(request:Request,q:str='',status:str='',priority:str=''):
        with Session(engine) as db:
            u=user(request,db)
            if not u:return redirect('/login')
            all_t=list(db.scalars(tickets_for(db,u)))
            counts={'Total':len(all_t),'Open':sum(t.status=='Open' for t in all_t),'In progress':sum(t.status=='In progress' for t in all_t),'Resolved':sum(t.status=='Resolved' for t in all_t),'Overdue':sum(sla(t)=='Overdue' for t in all_t)}
            filtered=[t for t in all_t if (not q or q.lower() in (t.title+' '+t.description+' '+str(t.id)).lower()) and (not status or t.status==status) and (not priority or t.priority==priority)]
            levels={p:sum(t.priority==p for t in all_t) for p in PRIORITIES}
            return templates.TemplateResponse(request,'dashboard.html',context(request,u=u,tickets=[serialize(t) for t in filtered],counts=counts,levels=levels,q=q,status=status,priority=priority,statuses=STATUSES,priorities=PRIORITIES))
    @app.get('/tickets/new',response_class=HTMLResponse)
    def new(request:Request):
        with Session(engine) as db:
            u=require(request,db); return templates.TemplateResponse(request,'new.html',context(request,u=u,categories=CATEGORIES))
    @app.post('/tickets/new')
    def create(request:Request,title:str=Form(...),description:str=Form(...),category:str=Form(...),token:str=Form(...)):
        csrf(request,token)
        if not 3<=len(title.strip())<=150 or not 5<=len(description.strip())<=5000 or category not in CATEGORIES: raise HTTPException(400,'Invalid ticket details')
        with Session(engine) as db:
            u=require(request,db); p=priority_for(title,description); created=now()
            t=Ticket(title=title.strip(),description=description.strip(),category=category,priority=p,status='Open',owner_id=u.id,created_at=created,due_at=created+timedelta(hours=PRIORITIES[p]))
            db.add(t);db.flush();tid=t.id;db.add(Activity(ticket_id=tid,actor_id=u.id,message='Ticket created; priority '+p,created_at=created));db.commit()
        return redirect(f'/tickets/{tid}')
    @app.get('/tickets/{tid}',response_class=HTMLResponse)
    def detail(request:Request,tid:int):
        with Session(engine) as db:
            u=require(request,db);t=accessible(db,u,tid)
            acts=db.execute(select(Activity,User.name).join(User,Activity.actor_id==User.id).where(Activity.ticket_id==tid).order_by(Activity.created_at.desc())).all()
            admins=list(db.scalars(select(User).where(User.role=='admin')))
            return templates.TemplateResponse(request,'detail.html',context(request,u=u,t=t,sla=sla(t),acts=acts,admins=admins,statuses=STATUSES,priorities=PRIORITIES,owner=db.get(User,t.owner_id),assignee=db.get(User,t.assignee_id) if t.assignee_id else None))
    @app.post('/tickets/{tid}/update')
    def update(request:Request,tid:int,status:str=Form(...),priority:str=Form(...),assignee:int=Form(0),token:str=Form(...)):
        csrf(request,token)
        if status not in STATUSES or priority not in PRIORITIES: raise HTTPException(400,'Invalid status or priority')
        with Session(engine) as db:
            u=require(request,db,True);t=accessible(db,u,tid)
            a=db.get(User,assignee) if assignee else None
            if assignee and (not a or a.role!='admin'):raise HTTPException(400,'Invalid assignee')
            if t.status=='Resolved' and status!='Resolved':raise HTTPException(400,'Resolved tickets are closed')
            old=t.status+' / '+t.priority
            if t.priority!=priority:t.due_at=t.created_at+timedelta(hours=PRIORITIES[priority])
            if status=='Resolved' and t.status!='Resolved':t.resolved_at=now()
            t.status=status;t.priority=priority;t.assignee_id=a.id if a else None
            db.add(Activity(ticket_id=tid,actor_id=u.id,message=f'Updated {old} → {status} / {priority}; assigned to {a.name if a else "nobody"}',created_at=now()));db.commit()
        return redirect(f'/tickets/{tid}')
    @app.post('/tickets/{tid}/comment')
    def comment(request:Request,tid:int,message:str=Form(...),token:str=Form(...)):
        csrf(request,token)
        if not 1<=len(message.strip())<=2000:raise HTTPException(400,'Invalid comment')
        with Session(engine) as db:
            u=require(request,db);accessible(db,u,tid);db.add(Activity(ticket_id=tid,actor_id=u.id,message=message.strip(),created_at=now()));db.commit()
        return redirect(f'/tickets/{tid}')
    @app.get('/api/tickets')
    def api(request:Request):
        with Session(engine) as db:
            u=require(request,db);return [serialize(t) for t in db.scalars(tickets_for(db,u))]
    @app.get('/api/tickets/{tid}')
    def api_detail(request:Request,tid:int):
        with Session(engine) as db:return serialize(accessible(db,require(request,db),tid))
    return app
app=create_app()
