from django.utils import timezone

def global_data(request):
    try:
        from .models import School
        schools = School.objects.all()
    except:
        schools = []
    return {
        'schools': schools,
        'now': timezone.now(),
    }
