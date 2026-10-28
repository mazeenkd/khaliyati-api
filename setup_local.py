"""Provision local environment and a unique initial admin; never used in production."""
import os
import secrets
from pathlib import Path

root=Path(__file__).resolve().parent
environment=root/'.env'
if not environment.exists():
    content=(root/'.env.example').read_text(encoding='utf-8').replace('SECRET_KEY=','SECRET_KEY='+secrets.token_urlsafe(64),1)
    environment.write_text(content,encoding='utf-8')
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.contrib.auth import get_user_model
User=get_user_model()
if not User.objects.filter(username='admin').exists():
    password=secrets.token_urlsafe(20)
    User.objects.create_superuser(username='admin',password=password)
    (root/'.admin-initial-password').write_text(password,encoding='utf-8')
    print('Initial admin created. Password saved locally in .admin-initial-password.')
else:
    print('Existing admin preserved.')
