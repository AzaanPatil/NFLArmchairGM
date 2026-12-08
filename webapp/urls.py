"""
URL configuration for webapp project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path

from webapp import views

urlpatterns = [
    # Phase 14.1: the React page itself, plus site-level pages.
    path('', views.spa_index, name='home'),
    path('healthz/', views.healthz, name='healthz'),
    path('privacy/', views.privacy, name='privacy'),
    path('terms/', views.terms, name='terms'),

    path('admin/', admin.site.urls),

    # Classic server-rendered allauth flow (login/logout/social redirect
    # handshake) — the React frontend links to these directly for now;
    # revisit allauth.headless for a pure-JSON auth flow if/when the SPA
    # needs one.
    path('accounts/', include('allauth.urls')),

    path('api/accounts/', include('accounts.urls')),
    path('api/sitecontrol/', include('sitecontrol.urls')),
    path('api/', include('content.urls')),
    path('api/rosters/', include('rosters.urls')),
    path('api/forum/', include('forum.urls')),
    path('api/gm/', include('gm.urls')),
    path('api/coach/', include('coach.urls')),
    path('api/mockdraft/', include('mockdraft.urls')),
    path('api/pickem/', include('pickem.urls')),
    path('api/trades/', include('trades.urls')),
]
