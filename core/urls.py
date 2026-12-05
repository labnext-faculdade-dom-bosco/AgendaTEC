"""
URL configuration for AgendaTEC project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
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
from django.urls import path, re_path, include
from event import views
from django.conf import settings
from django.views.static import serve

urlpatterns = [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    path("calendar/", views.CalendarView.as_view(), name="calendar"),
    path("api/events/", views.EventListView.as_view(), name="event-list"),
    path("api/events/<int:pk>/students/", views.EventStudentsView.as_view(), name="event-students"),
    path("api/disciplines/<int:pk>/moodle-activities/", views.MoodleActivitiesView.as_view(), name="moodle-activities"),
    path('accounts/', include('allauth.urls')),
    path("", admin.site.urls),
]
