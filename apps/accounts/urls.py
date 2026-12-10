from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("activate/<uidb64>/<token>/", views.activate_account_view, name="activate"),

    path("profile/", views.profile_view, name="profile"),
    path("settings/", views.account_settings_view, name="settings"),

    path("password-change/", views.AppPasswordChangeView.as_view(), name="password_change"),
    path("password-change/done/", views.AppPasswordChangeDoneView.as_view(), name="password_change_done"),

    path("password-reset/", views.AppPasswordResetView.as_view(), name="password_reset"),
    path("password-reset/done/", views.AppPasswordResetDoneView.as_view(), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", views.AppPasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("reset/done/", views.AppPasswordResetCompleteView.as_view(), name="password_reset_complete"),

    path("organizations/", views.OrganizationListView.as_view(), name="organization_list"),
    path("organizations/create/", views.organization_create_view, name="organization_create"),
    path("organizations/<uuid:pk>/", views.OrganizationDetailView.as_view(), name="organization_detail"),
    path("organizations/<uuid:pk>/edit/", views.organization_edit_view, name="organization_edit"),
    path("organizations/<uuid:pk>/members/assign/", views.organization_assign_member_view, name="organization_assign_member"),
    path("organizations/<uuid:pk>/members/<uuid:user_id>/role/", views.organization_update_member_role_view, name="organization_update_member_role"),
    path("organizations/<uuid:pk>/members/<uuid:user_id>/toggle-active/", views.organization_toggle_member_active_view, name="organization_toggle_member_active"),
    path("organizations/<uuid:pk>/members/<uuid:user_id>/remove/", views.organization_remove_member_view, name="organization_remove_member"),
    path("organizations/<uuid:pk>/invitations/create/", views.organization_invite_member_view, name="organization_invite_member"),
    path("organizations/<uuid:pk>/invitations/<uuid:invitation_id>/revoke/", views.organization_revoke_invitation_view, name="organization_revoke_invitation"),
    path("invitations/<str:token>/accept/", views.accept_invitation_view, name="accept_invitation"),
]
