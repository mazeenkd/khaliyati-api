import uuid
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from .models import Category, Product, Wilaya, Order

@override_settings(SECURE_SSL_REDIRECT=False)
class MerchantDashboardTests(TestCase):
    def test_staff_only_sees_permitted_areas_and_metrics(self):
        user=get_user_model().objects.create_user('catalog-editor',password='test-only-password',is_staff=True)
        user.user_permissions.add(Permission.objects.get(codename='view_product',content_type__app_label='store'))
        category=Category.objects.create(name='Natural',slug='natural')
        Product.objects.create(name='Miswak',slug='miswak',category=category)
        self.client.force_login(user)
        response=self.client.get('/admin/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'merchant-sidebar')
        self.assertContains(response,'/admin/store/product/')
        self.assertNotContains(response,'/admin/store/order/')
        self.assertEqual(len(response.context['merchant_metrics']),1)
        self.assertEqual(response.context['merchant_metrics'][0]['value'],1)

    def test_overview_uses_actual_order_totals_and_statuses(self):
        user=get_user_model().objects.create_superuser('owner',password='test-only-password')
        wilaya=Wilaya.objects.create(code=16,name='Alger',home_delivery_price=600,office_delivery_price=400)
        fields=dict(wilaya=wilaya,wilaya_name='Alger',first_name='Example',last_name='Customer',phone='0555123456',commune='Alger',delivery_method='home',subtotal=1000,shipping=600,total=1600,request_fingerprint='x'*64)
        Order.objects.create(idempotency_key=uuid.uuid4(),status='pending',**fields)
        Order.objects.create(idempotency_key=uuid.uuid4(),status='delivered',is_paid=True,**fields)
        Order.objects.create(idempotency_key=uuid.uuid4(),status='cancelled',is_paid=True,**fields)
        self.client.force_login(user)
        response=self.client.get('/admin/')
        self.assertEqual(response.status_code,200)
        metrics=response.context['merchant_metrics']
        self.assertEqual(metrics[0]['value'],3)
        self.assertEqual(metrics[1]['value'],1)
        self.assertEqual(metrics[2]['value'],1600)
        self.assertEqual(response.context['merchant_period_orders'],3)
        self.assertEqual(sum(day['count'] for day in response.context['merchant_chart']),3)

    def test_login_keeps_native_authentication_form(self):
        response=self.client.get('/admin/login/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'merchant-login-layout')
        self.assertContains(response,'name="csrfmiddlewaretoken"')
        self.assertContains(response,'name="username"')
        self.assertContains(response,'name="password"')
