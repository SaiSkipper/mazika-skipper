from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("song/<int:pk>/", views.song_detail, name="song_detail"),
    path("song/<int:pk>/preview/", views.song_preview, name="song_preview"),
    path("register/", views.register, name="register"),
    path("profile/photo/", views.profile_photo, name="profile_photo"),
    path("users/<str:username>/", views.public_profile, name="public_profile"),
    path("songs/submit/", views.submit_song, name="submit_song"),
    path("song/<int:pk>/react/", views.react_to_song, name="react_to_song"),
    path("song/<int:pk>/review/", views.add_review, name="add_review"),
    path("song/<int:pk>/comment/", views.add_comment, name="add_comment"),
    path("comments/<int:pk>/delete/", views.delete_comment, name="delete_comment"),
    path("reviews/<int:pk>/reply/", views.add_reply, name="add_reply"),
    path("replies/<int:pk>/delete/", views.delete_reply, name="delete_reply"),
]
