from io import BytesIO

from django.http import HttpResponse
from PIL import Image, ImageOps

from studio.services.common import endpoint, profile
from studio.services.photo import clean_photo


@endpoint("POST", onboarding=True)
def upload(request):
    image = clean_photo(request.FILES.get("image"))
    with Image.open(BytesIO(image)) as decoded:
        thumb = ImageOps.fit(decoded, (192, 192), method=Image.Resampling.LANCZOS)
        out = BytesIO()
        thumb.save(out, format="JPEG", quality=85)
    p = profile(request.user)
    p.avatar = out.getvalue()
    p.save(update_fields=["avatar"])
    return {"ok": True}


def current(request):
    if request.method != "GET" or not request.user.is_authenticated:
        return HttpResponse(status=404)
    data = profile(request.user).avatar
    response = HttpResponse(bytes(data), content_type="image/jpeg") if data else HttpResponse(status=404)
    response["Cache-Control"] = "private, no-store"
    return response
