from django.urls import path
from . import api

urlpatterns=[
    path('health/',api.Health.as_view()), path('products/',api.ProductList.as_view()),
    path('products/<str:slug>/',api.ProductDetail.as_view()), path('categories/',api.CategoryList.as_view()),
    path('packs/',api.PackList.as_view()), path('wilayas/',api.WilayaList.as_view()),
    path('storefront/',api.Storefront.as_view()), path('orders/',api.OrderCreate.as_view()),
    path('contact/',api.ContactCreate.as_view()),
]
