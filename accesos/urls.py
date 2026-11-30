from django.urls import path
from . import views
app_name = 'accesos'
urlpatterns = [
    path('', views.Workspace.as_view(), name='home'),
    path('administrar/', views.Grants.as_view(), name='grants'),
    path('usuarios/nuevo/', views.AccountCreate.as_view(), name='account_create'),
    path('asignar/', views.GrantEdit.as_view(), name='grant_create'),
    path('asignar/<int:pk>/', views.GrantEdit.as_view(), name='grant_edit'),
    path('registro/<str:entity>/', views.Records.as_view(), name='records'),
    path('registro/<str:entity>/crear/<int:teacher>/', views.RecordEdit.as_view(), name='create'),
    path('registro/<str:entity>/<str:pk>/', views.RecordDetail.as_view(), name='detail'),
    path('registro/<str:entity>/<str:pk>/editar/', views.RecordEdit.as_view(), name='edit'),
    path('registro/<str:entity>/<str:pk>/archivar/', views.RecordArchive.as_view(), name='archive'),
]
