from django.urls import path, re_path
from django.views.generic import RedirectView

from studio import accounts, avatar, analytics, assistant, kitchen, pages

urlpatterns = [
    path("", pages.screen, name="home"),
    path("api/auth/<str:action>", accounts.account),
    path("api/profile/avatar", avatar.current),
    path("api/profile/avatar/upload", avatar.upload),
    path("api/profile", accounts.personal),
    path("api/foods", kitchen.catalog),
    path("api/recipes", kitchen.recipes),
    path("api/diary", kitchen.diary),
    path("api/photo/label", assistant.label),
    path("api/photo/analyze", assistant.analyze),
    path("api/assistant/chat", assistant.chat),
    path("api/agent/notice", assistant.notice),
    path("api/analytics", analytics.analytics),
    path("api/events", analytics.interaction),
    re_path(r"^reset/[^/]+/[^/]+/?$", pages.screen, {"page": "reset"}),
    re_path(r"^admin/analytics/?$", pages.screen, {"page": "analytics"}),
    path("api/menu", assistant.menu_config),
    path("api/menu/generate", assistant.menu_generate),
    path("api/menu/<int:generation_id>", assistant.menu_status),
    path("api/menu/<int:generation_id>/feedback", assistant.menu_feedback),
]
for page in set(pages.TITLES) - {"home", "reset", "analytics"}:
    urlpatterns.append(re_path(rf"^{page}/?$", pages.screen, {"page": page}, name=page))
for old, new in (("signup", "register"), ("journal", "diary"), ("plan", "diary")):
    urlpatterns.append(re_path(rf"^{old}/?$", RedirectView.as_view(url="/" + new, query_string=True)))
