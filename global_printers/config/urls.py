"""
Root URL configuration for GLOBAL PRINTERS ERP.

- /           -> opens the ERP (login page if not logged in)
- /erp/       -> the ERP screens (staff login required)
- /login/, /logout/, /register/ -> user accounts
- /admin/     -> Django admin (users, staff access)
- /media/     -> uploaded files (login required)
"""
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.urls import include, path
from django.views.static import serve
from django.views.generic import RedirectView

from erp.views.common import register


@login_required
def media(request, path):
    """An uploaded file (vendor image / document). Logged-in users only."""
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path('', RedirectView.as_view(pattern_name='erp:dashboard'), name='home'),
    path('erp/', include('erp.urls')),

    # Accounts
    path('login/', auth_views.LoginView.as_view(template_name='erp/auth/login.html', redirect_authenticated_user=True),
         name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),  # POST only
    path('register/', register, name='register'),

    path('admin/', admin.site.urls),

    # Uploaded files (vendor image / document): only for logged-in users
    path('media/<path:path>', media, name='media'),
]
