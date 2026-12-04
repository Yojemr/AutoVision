from django.conf import settings
from django.shortcuts import render


def dashboard(request):
    return render(request, "parking/dashboard.html", context(request))


def movements(request):
    return render(request, "parking/movements.html", context(request))


def lookup(request):
    return render(request, "parking/lookup.html", context(request))


def context(request):
    return {"api_url": settings.BACKEND_API_URL, "active_page": request.resolver_match.url_name}
