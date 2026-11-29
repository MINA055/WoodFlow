from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.urls import include, path, reverse_lazy
from django.views.static import serve as serve_media_file
from woodflow_project.health import healthz
from store import views as store_views

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("account/password/change/", login_required(auth_views.PasswordChangeView.as_view(
        template_name="registration/password_change_form.html",
        success_url=reverse_lazy("password_change_done"),
    ), login_url="login"), name="password_change"),
    path("account/password/change/done/", auth_views.PasswordChangeDoneView.as_view(
        template_name="registration/password_change_done.html",
    ), name="password_change_done"),
    # Generated design images must never be served directly through Django's public /media/ helper.
    path("media/designs/<path:path>", store_views.block_public_design_media),
    path("media/private_designs/<path:path>", store_views.block_public_design_media),
    # Public product/library media for the hosted demo. Private design previews stay blocked above.
    path("media/<path:path>", serve_media_file, {"document_root": settings.MEDIA_ROOT}),
    path("", include("store.urls")),
]

urlpatterns += i18n_patterns(
    prefix_default_language=False,
)

