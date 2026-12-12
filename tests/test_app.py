import re
from datetime import timedelta
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from app import create_app, priority_for, sla, now

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app('sqlite:///'+str(tmp_path/'test.db'),testing=True)) as c: yield c

def token(response): return re.search(r'name="token" value="([^"]+)"',response.text).group(1)
def login(c,role='employee'):
    page=c.get('/login')
    return c.post('/login',data={'email':role+'@example.com','password':('Admin' if role=='admin' else 'Employee')+'Demo!123','token':token(page)},follow_redirects=False)
def create(c,title='Database outage',description='All service requests are failing'):
    return c.post('/tickets/new',data={'title':title,'description':description,'category':'Software','token':token(c.get('/tickets/new'))},follow_redirects=False)

def test_health(client): assert client.get('/health').json()=={'status':'ok'}
def test_requires_login(client): assert client.get('/api/tickets').status_code==401
def test_dashboard_redirect(client): assert client.get('/',follow_redirects=False).headers['location']=='/login'
def test_wrong_password(client):
    assert client.post('/login',data={'email':'admin@example.com','password':'wrong','token':token(client.get('/login'))}).status_code==401
def test_login(client):
    assert login(client).status_code==303
    assert 'Service desk dashboard' in client.get('/').text
    assert len(client.get('/api/tickets').json())==6

def test_create(client):
    login(client); r=create(client); assert r.status_code==303
    tid=r.headers['location'].split('/')[-1]; t=client.get('/api/tickets/'+tid).json()
    assert t['priority']=='Critical' and t['status']=='Open' and t['sla']=='On track'

def test_invalid_ticket(client):
    login(client); assert create(client,'x').status_code==400

def test_csrf(client):
    login(client); assert client.post('/logout',data={'token':'wrong'}).status_code==403

def test_employee_cannot_update(client):
    login(client); assert client.post('/tickets/1/update',data={'status':'Resolved','priority':'High','token':token(client.get('/tickets/1'))}).status_code==403

def test_admin_update(client):
    login(client,'admin');r=client.post('/tickets/1/update',data={'status':'Resolved','priority':'High','assignee':1,'token':token(client.get('/tickets/1'))},follow_redirects=False)
    assert r.status_code==303; t=client.get('/api/tickets/1').json(); assert t['status']=='Resolved' and t['assignee_id']==1

def test_invalid_assignee(client):
    login(client,'admin');assert client.post('/tickets/1/update',data={'status':'Open','priority':'High','assignee':2,'token':token(client.get('/tickets/1'))}).status_code==400

def test_comment(client):
    login(client);r=client.post('/tickets/1/comment',data={'message':'Reproduced the issue','token':token(client.get('/tickets/1'))});assert 'Reproduced the issue' in r.text

def test_search(client):
    login(client);r=client.get('/?q=VPN');assert 'VPN connection unavailable' in r.text and 'Laptop display flickering' not in r.text

def test_isolation(client):
    login(client,'admin');tid=create(client).headers['location'].split('/')[-1]
    login(client,'employee'); assert client.get('/api/tickets/'+tid).status_code==404
    assert client.get('/tickets/'+tid).status_code==404

def test_logout(client):
    login(client); client.post('/logout',data={'token':token(client.get('/'))});assert client.get('/api/tickets').status_code==401

@pytest.mark.parametrize('title,expected',[('network outage','Critical'),('vpn issue','High'),('installation request','Low'),('printer broken','Medium')])
def test_priority(title,expected): assert priority_for(title,'')==expected

def test_sla():
    at=now();t=SimpleNamespace(due_at=at-timedelta(hours=1),resolved_at=None)
    assert sla(t,at)=='Overdue';t.resolved_at=at;assert sla(t,at)=='Breached';t.resolved_at=at-timedelta(hours=2);assert sla(t,at)=='Met'
