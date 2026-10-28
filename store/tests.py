import uuid
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .models import Category, Product, ProductVariant, ProductImage, Pack, Wilaya, Order, ContactMessage
from .services import transition_order

@override_settings(ALLOWED_HOSTS=['testserver'],SECURE_SSL_REDIRECT=False,REST_FRAMEWORK={'DEFAULT_THROTTLE_RATES':{'orders':'1000/hour','contact':'1000/hour'}})
class StoreTests(TestCase):
    def setUp(self):
        self.client=APIClient()
        self.category=Category.objects.create(name='Natural',slug='natural')
        self.product=Product.objects.create(name='Miswak',slug='miswak',category=self.category,type='oral-care',short_description='Natural stick')
        self.variant=ProductVariant.objects.create(product=self.product,sku='MISWAK-1',label='One stick',size_unit='piece',price=250,stock_quantity=8,is_default=True)
        ProductImage.objects.create(product=self.product,image_url='/images/test.webp')
        self.wilaya=Wilaya.objects.create(code=16,name='Alger',home_delivery_price=600,office_delivery_price=400)
        self.pack=Pack.objects.create(name='Pack',slug='pack',price=1000,original_price=1200,stock_quantity=3)
    def payload(self,**changes):
        data={'customer':{'firstName':'Amine','lastName':'Test','phone':'0555123456','wilaya':16,'commune':'Alger','address':'Rue de test 12','deliveryMethod':'home'},
            'items':[{'kind':'product','id':self.variant.pk,'quantity':2}], 'idempotencyKey':str(uuid.uuid4())}
        data.update(changes)
        return data
    def submit(self,data): return self.client.post('/api/orders/',data,format='json')
    def test_server_prices_shipping_and_stock(self):
        data=self.payload()
        data['items'][0]['unitPrice']=1
        data['total']=1
        response=self.submit(data)
        self.assertEqual(response.status_code,201,response.data)
        self.assertEqual(response.data['total'],Decimal('1100'))
        self.assertFalse(response.data['isMock'])
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity,6)
        item=Order.objects.get().items.get()
        self.assertEqual(item.unit_price,250)
    def test_idempotency_prevents_repeat_and_conflicting_reuse(self):
        data=self.payload()
        self.assertEqual(self.submit(data).status_code,201)
        self.assertEqual(self.submit(data).status_code,200)
        self.assertEqual(Order.objects.count(),1)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity,6)
        data['items'][0]['quantity']=3
        self.assertEqual(self.submit(data).status_code,409)
    def test_insufficient_stock_rolls_back_entire_order(self):
        data=self.payload(items=[{'kind':'pack','id':self.pack.pk,'quantity':2},{'kind':'product','id':self.variant.pk,'quantity':99}])
        self.assertEqual(self.submit(data).status_code,409)
        self.assertEqual(Order.objects.count(),0)
        self.pack.refresh_from_db()
        self.assertEqual(self.pack.stock_quantity,3)
    def test_duplicate_lines_cannot_bypass_stock_limit(self):
        data=self.payload(items=[{'kind':'product','id':self.variant.pk,'quantity':5},{'kind':'product','id':self.variant.pk,'quantity':5}])
        self.assertEqual(self.submit(data).status_code,409)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity,8)
    def test_cancel_restocks_once_and_preserves_snapshots(self):
        self.submit(self.payload())
        order=Order.objects.get()
        transition_order(order.pk,'cancelled')
        transition_order(order.pk,'cancelled')
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity,8)
        with self.assertRaises(DjangoValidationError): transition_order(order.pk,'confirmed')
        self.variant.price=900
        self.variant.save()
        self.assertEqual(order.items.get().unit_price,250)
    def test_invalid_customer_data_and_unavailable_delivery(self):
        for changes in [{'phone':'123'},{'address':''},{'wilaya':999}]:
            data=self.payload(); data['customer'].update(changes)
            self.assertEqual(self.submit(data).status_code,400)
        data=self.payload();data['customer'].update(deliveryMethod='office',address='')
        response=self.submit(data)
        self.assertEqual(response.status_code,201)
        self.assertEqual(response.data['shipping'],400)
    def test_inactive_catalog_cannot_be_ordered(self):
        self.category.is_active=False;self.category.save()
        self.assertEqual(self.client.get('/api/products/').data,[])
        self.assertEqual(self.submit(self.payload()).status_code,400)
    def test_new_category_type_and_unit_are_public(self):
        response=self.client.get('/api/products/')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data[0]['type'],'oral-care')
        self.assertEqual(response.data[0]['variants'][0]['label'],'One stick')
        self.assertEqual(response.data[0]['variants'][0]['sizeUnit'],'piece')
    def test_public_cannot_read_orders_or_edit_catalog(self):
        self.assertEqual(self.client.get('/api/orders/').status_code,405)
        self.assertEqual(self.client.post('/api/products/',{},format='json').status_code,405)
        self.assertEqual(self.client.get('/admin/').status_code,302)
        self.assertEqual(self.client.get('/api/storefront/').status_code,200)
    def test_contact_message_persists_but_is_not_publicly_listed(self):
        response=self.client.post('/api/contact/',{'name':'Amine','email':'amine@example.com','message':'A question about the products'},format='json')
        self.assertEqual(response.status_code,201)
        self.assertEqual(ContactMessage.objects.count(),1)
        self.assertEqual(self.client.get('/api/contact/').status_code,405)
    def test_admin_dashboard_and_order_form(self):
        user=get_user_model().objects.create_superuser('admin','admin@example.com','test-password-not-used-in-installation')
        self.client.force_login(user)
        self.submit(self.payload())
        response=self.client.get('/admin/')
        self.assertEqual(response.status_code,200)
        order=Order.objects.get()
        self.assertContains(response,order.number)
        self.assertEqual(self.client.get(f'/admin/store/order/{order.pk}/change/').status_code,200)
