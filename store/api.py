import re
from django.conf import settings
from django.db import IntegrityError
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from .models import (Category, Product, ProductImage, ProductAttribute, ProductVariant, Pack,
    PackItem, Wilaya, SiteSettings, ContentSection, NavigationLink, ValueItem, FAQ, Testimonial, ContactMessage, Order)
from .services import create_order, order_receipt, Conflict

def asset(obj,request,field='image',url='image_url'):
    file=getattr(obj,field,None)
    if file: return request.build_absolute_uri(file.url)
    return getattr(obj,url,'') or '/images/products/honey.webp'

def category_data(c,request):
    return {'id':c.pk,'name':c.name,'slug':c.slug,'description':c.description,'image':asset(c,request)}

def product_data(p,request):
    return {'id':p.pk,'name':p.name,'slug':p.slug,'shortDescription':p.short_description,
        'description':p.description,'type':p.type,'category':category_data(p.category,request),
        'images':[{'id':i.pk,'src':asset(i,request),'alt':i.alt or p.name,'isPrimary':i.is_primary} for i in p.images.all()] or [{'id':0,'src':asset(p.category,request),'alt':p.name,'isPrimary':True}],
        'variants':[{'id':v.pk,'sku':v.sku,'label':v.label,'sizeValue':v.size_value,'sizeUnit':v.size_unit,
            'price':v.price,'compareAtPrice':v.compare_at_price,'stockQuantity':v.stock_quantity,'isDefault':v.is_default} for v in p.variants.all()],
        'attributes':[{'label':a.label,'value':a.value} for a in p.attributes.all()],
        'rating':0,'reviewCount':0,'isFeatured':p.is_featured,'isBestSeller':p.is_best_seller,'tags':p.tags}

def product_queryset():
    return Product.objects.filter(is_active=True,category__is_active=True,variants__is_active=True).distinct().select_related('category').prefetch_related(
        Prefetch('images',queryset=ProductImage.objects.filter(is_active=True).order_by('-is_primary','sort_order','id')),
        Prefetch('variants',queryset=ProductVariant.objects.filter(is_active=True)),
        Prefetch('attributes',queryset=ProductAttribute.objects.filter(is_active=True)))

class PublicView(APIView):
    permission_classes=[AllowAny]
    authentication_classes=[]

class ProductList(PublicView):
    def get(self,request):
        products=product_queryset()
        if request.query_params.get('category'): products=products.filter(category__slug=request.query_params['category'])
        if request.query_params.get('q'):
            q=request.query_params['q'][:200]
            products=products.filter(Q(name__icontains=q)|Q(category__name__icontains=q)|Q(short_description__icontains=q))
        return Response([product_data(p,request) for p in products])

class ProductDetail(PublicView):
    def get(self,request,slug): return Response(product_data(get_object_or_404(product_queryset(),slug=slug),request))

class CategoryList(PublicView):
    def get(self,request): return Response([category_data(c,request) for c in Category.objects.filter(is_active=True)])

class PackList(PublicView):
    def get(self,request):
        packs=Pack.objects.filter(is_active=True).prefetch_related(Prefetch('items',queryset=PackItem.objects.filter(is_active=True)))
        return Response([{'id':p.pk,'slug':p.slug,'name':p.name,'description':p.description,'image':asset(p,request),
            'price':p.price,'originalPrice':p.original_price,'stockQuantity':p.stock_quantity,
            'items':[{'name':i.name,'quantity':i.quantity} for i in p.items.all()]} for p in packs])

class WilayaList(PublicView):
    def get(self,request):
        return Response([{'code':w.code,'name':w.name,'homeDeliveryPrice':w.home_delivery_price,
            'officeDeliveryPrice':w.office_delivery_price} for w in Wilaya.objects.filter(is_active=True)])

class Storefront(PublicView):
    def get(self,request):
        site=SiteSettings.objects.first() or SiteSettings()
        keys=['brand_name','tagline','announcement','phone','whatsapp','email','instagram','facebook','working_hours',
            'hero_title','hero_highlight','hero_eyebrow','hero_description','hero_cta_label','hero_cta_url',
            'primary_color','accent_color','background_color','footer_text','terms','shipping_policy','seo_title','seo_description']
        camel=lambda value: value.split('_')[0]+''.join(x.title() for x in value.split('_')[1:])
        data={camel(key):getattr(site,key) for key in keys}
        data['logo']=request.build_absolute_uri(site.logo.url) if site.logo else ''
        data['heroImage']=asset(site,request,'hero_image','hero_image_url')
        sections=[{'key':s.key,'eyebrow':s.eyebrow,'title':s.title,'body':s.body,'image':asset(s,request),
            'buttonLabel':s.button_label,'buttonUrl':s.button_url,'isActive':s.is_active} for s in ContentSection.objects.all()]
        return Response({'settings':data,'navigation':[{'label':n.label,'url':n.url} for n in NavigationLink.objects.filter(is_active=True)],
            'sections':sections,'values':[{'group':v.group,'title':v.title,'body':v.body,'icon':v.icon} for v in ValueItem.objects.filter(is_active=True)],
            'faqs':list(FAQ.objects.filter(is_active=True).values('category','question','answer')),
            'testimonials':list(Testimonial.objects.filter(is_active=True).values('name','city','text','rating','is_example'))})

class CustomerSerializer(serializers.Serializer):
    firstName=serializers.CharField(min_length=2,max_length=100)
    lastName=serializers.CharField(min_length=2,max_length=100)
    phone=serializers.CharField(max_length=40)
    wilaya=serializers.IntegerField(min_value=1,max_value=999)
    commune=serializers.CharField(min_length=2,max_length=150)
    address=serializers.CharField(max_length=500,allow_blank=True,required=False,default='')
    deliveryMethod=serializers.ChoiceField(choices=['home','office'])
    notes=serializers.CharField(max_length=500,allow_blank=True,required=False,default='')
    def validate_phone(self,value):
        number=re.sub(r'[\s().-]','',value)
        if not re.fullmatch(r'(?:0|\+213|00213)[567]\d{8}',number):
            raise serializers.ValidationError('أدخل رقم هاتف جزائري صحيحاً.')
        return number
    def validate(self,data):
        if data['deliveryMethod']=='home' and len(data.get('address',''))<5:
            raise serializers.ValidationError({'address':'أدخل عنوان التوصيل كاملاً.'})
        return data

class OrderLineSerializer(serializers.Serializer):
    kind=serializers.ChoiceField(choices=['product','pack'])
    id=serializers.IntegerField(min_value=1)
    quantity=serializers.IntegerField(min_value=1,max_value=99)

class OrderSerializer(serializers.Serializer):
    customer=CustomerSerializer()
    items=OrderLineSerializer(many=True,allow_empty=False,max_length=100)
    idempotencyKey=serializers.UUIDField()

class OrderCreate(PublicView):
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='orders'
    def post(self,request):
        serializer=OrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try: order,created=create_order(serializer.validated_data)
        except IntegrityError:
            existing=Order.objects.filter(idempotency_key=serializer.validated_data['idempotencyKey']).first()
            if not existing: raise
            order,created=create_order(serializer.validated_data)
        return Response(order_receipt(order),status=201 if created else 200)

class MessageSerializer(serializers.ModelSerializer):
    name=serializers.CharField(min_length=2,max_length=120)
    message=serializers.CharField(min_length=10,max_length=5000)
    class Meta:
        model=ContactMessage
        fields=['name','email','message']

class ContactCreate(PublicView):
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='contact'
    def post(self,request):
        serializer=MessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail':'تم استلام رسالتك.'},status=201)

class Health(PublicView):
    def get(self,request): return Response({'status':'ok'})
