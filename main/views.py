from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.hashers import make_password, check_password
from django.http import JsonResponse, HttpResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Sum, Count, Q, Window, F, Avg
from django.db.models.functions import Rank
from django.core.cache import cache
from django.urls import reverse
from django.conf import settings
from django.core.files.base import ContentFile
from collections import defaultdict
import json
import csv
import os
import io
import requests

from .models import (
    Visit, UserProfile, PasswordGate, FormGroup, Subject, Entry,
    Document, Video, UploadedFile, Homework
)

# ---------- Helpers ----------

def get_grade(mark):
    if mark is None:
        return '-'
    if mark >= 70:
        return 'A'
    if mark >= 60:
        return 'B'
    if mark >= 50:
        return 'C'
    if mark >= 40:
        return 'D'
    return 'U'

GRADE_COLORS = {'A': '#000080', 'B': '#004080', 'C': '#6a1b9a', 'D': 'orange', 'U': '#c00000'}

def build_grouped_results(subject_results):
    grouped_results = []
    final_grades = []
    groups = defaultdict(list)
    for e in subject_results:
        base = e.subject.name.replace(' PAPER 1', '').replace(' PAPER 2', '').replace(' PAPER 3', '').strip()
        e.paper_grade = get_grade(e.student_mark)
        groups[base].append(e)

    for base, papers in groups.items():
        marks = [p.student_mark or 0 for p in papers]
        avg = sum(marks) / len(marks) if marks else 0
        fg = get_grade(avg)
        grouped_results.append({
            'subject': base,
            'papers': papers,
            'average': round(avg, 1),
            'final_grade': fg,
            'final_color': GRADE_COLORS.get(fg, 'black'),
            'rowspan': len(papers),
        })
        final_grades.append({'subject': base, 'average': round(avg, 1), 'final_grade': fg})
    return grouped_results, final_grades

def ranked_entries(form_number=None):
    qs = Entry.objects.all()
    if form_number:
        qs = qs.filter(form_number=form_number)
    ranking = (
        qs.values('student_name', 'form_number', 'account')
        .annotate(
            total_marks=Sum('student_mark'),
            subjects_passed=Count('id', filter=Q(student_mark__gte=50)),
            subjectspassed=Count('id', filter=Q(student_mark__gte=1)),
            efficiency=Sum('student_mark') / Count('id', filter=Q(student_mark__gte=1)),
        )
        .order_by('-total_marks')
    )
    out = []
    for i, s in enumerate(ranking, start=1):
        s['rank'] = i
        out.append(s)
    return out

# ---------- Static / Simple Pages ----------

def results(request):
    subjects = Entry.objects.filter(student_mark__gte=50).values('subject').annotate(count=Count('subject')).order_by('-count')
    passed_subjects_by_form = subjects[:20]
    return render(request, 'main/res.html', {'passed_subjects_by_form': passed_subjects_by_form, 'subjects': subjects})

def privacy_policy(request):
    return render(request, 'main/video_list.html', {
        'APP_CREATED': '2026-01-10',
        'last_updated': '2026-03-10',
        'SILVER': "SilvertonTinotendaKuimba",
        'App': 'E-RISE',
        'EMAIL': 'kuimbasilverton@gmail.com',
    })

def ranking(request):
    form_numbers = range(1, 5)
    base_qs = Entry.objects.filter(form_number__in=form_numbers)
    ranking_data = (
        base_qs.values('student_name', 'form_number', 'account')
        .annotate(
            total_marks=Sum('student_mark'),
            subjects_passed=Count('id', filter=Q(student_mark__gte=50)),
            subjectspassed=Count('id', filter=Q(student_mark__gte=1)),
            efficiency=Sum('student_mark') / Count('id', filter=Q(student_mark__gte=1))
        )
        .annotate(rank=Window(expression=Rank(), order_by=F('total_marks').desc()))
        .order_by('rank')[:400]
    )
    return render(request, 'main/ranking.html', {'ranking_data': list(ranking_data)})

def rankin(request):
    context = {}
    keys = {1: 'ranking_data', 2: 'ranking_dat', 3: 'ranking_da', 4: 'ranking_d', 5: 'ranking_y', 6: 'ranking_'}
    for form_num in range(1, 7):
        context[keys[form_num]] = ranked_entries(form_num)
    return render(request, 'main/IQ.html', context)

def rank(request):
    context = {}
    keys = {1: 'ranking_data', 2: 'ranking_dat', 3: 'ranking_da', 4: 'ranking_d', 5: 'ranking_y', 6: 'ranking_'}
    for form_num in range(1, 7):
        context[keys[form_num]] = ranked_entries(form_num)
    return render(request, 'main/show_files.html', context)

def math_solver_page(request):
    return render(request, 'main/chatbot.html')

def splash_view(request):
    return render(request, 'main/splash_view.html')

@login_required
def home(request):
    return render(request, 'main/splash_view.html')

def biology(request):
    logged_in_users = User.objects.all()
    total_users = logged_in_users.count()
    total_money = total_users * 5
    return render(request, 'main/bio.html', {'logged_in_users': logged_in_users, 'total_users': total_users, 'total_money': total_money})

def premium_view(request):
    return render(request, 'main/premium.html')

def y_view(request):
    return render(request, 'main/8.html')

def manage(request):
    return render(request, 'main/manage.html')

# ---------- Auth / Profile ----------

def add_account(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        if not username or not password:
            messages.error(request, 'Username and password required.')
            return redirect('add_account')
        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists.')
            return redirect('add_account')
        user = User.objects.create_user(username=username, email=email, password=password)
        UserProfile.objects.get_or_create(user=user)
        messages.success(request, 'Account created successfully!')
        return redirect('login')
    return render(request, 'main/add_account.html')

@login_required
def balance(request):
    # FIXED: Old code set balance=25 on every page load (free money bug)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, 'main/balance.html', {'balance': profile.balance})

@login_required
def check_payment(request):
    # FIXED: Old code made ANYONE premium for free just by visiting URL.
    # Now: only staff can manually activate, real EcoCash verification goes here.
    if not request.user.is_staff:
        return JsonResponse({'status': 'error', 'message': 'Payment verification required. Contact admin.'}, status=403)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    profile.is_premium = True
    profile.save()
    return JsonResponse({'status': 'success', 'message': 'Premium activated!'})

def friends_view(request):
    logged_in_users = User.objects.all().select_related('profile')
    total_users = logged_in_users.count()
    ranking_data = (
        Entry.objects.filter(form_number__in=range(1, 5))
        .values('account')
        .annotate(total_marks=Sum('student_mark'), subjects_passed=Count('id', filter=Q(student_mark__gte=50)))
        .order_by('-total_marks')[:10]
    )
    rank_dict = {}
    rank = 5.0
    for student in ranking_data:
        account = str(student['account'])
        if account and account not in rank_dict:
            rank_dict[account] = rank
            rank -= 0.5
    return render(request, 'main/friends.html', {
        'logged_in_users': logged_in_users, 'total_users': total_users, 'rank_dict': rank_dict
    })

@login_required
def notifications_view(request):
    return render(request, 'main/notifications.html')

@login_required
def privacy_view(request):
    return render(request, 'main/privacy.html')

# ---------- Password Gate - FIXED: now uses DB, not hardcoded ----------

@csrf_exempt
def password_gate_view(request):
    if request.method == 'POST':
        try:
            step = int(request.POST.get('step', 0))
        except ValueError:
            return JsonResponse({'error': 'Invalid step'}, status=400)
        pw = request.POST.get('password', '')
        gate, _ = PasswordGate.objects.get_or_create(id=1)
        # First time: gate has plain '123','456','789' - migrate to hashed
        passwords = [gate.password1, gate.password2, gate.password3]
        if step < 1 or step > 3:
            return JsonResponse({'error': 'Invalid step'}, status=400)
        stored = passwords[step - 1]
        # Support both plain (old) and hashed (new)
        ok = (pw == stored) or check_password(pw, stored)
        if ok:
            return JsonResponse({'success': True})
        return JsonResponse({'error': 'Incorrect password'}, status=400)
    return render(request, 'main/password_gate.html')

def account_security_view(request):
    gate, _ = PasswordGate.objects.get_or_create(id=1)
    if request.method == "POST":
        current_password = request.POST.get('password', '').strip()
        new_password = request.POST.get('new_password', '').strip()
        confirm_password = request.POST.get('confirm_password', '').strip()
        # Check current - support plain + hashed
        if not (current_password == gate.password1 or check_password(current_password, gate.password1)):
            messages.error(request, "Wrong current password")
            return redirect('account_security')
        if new_password != confirm_password:
            messages.error(request, "New password and confirm password do not match.")
            return redirect('account_security')
        if not new_password:
            messages.error(request, "New password cannot be empty.")
            return redirect('account_security')
        hashed = make_password(new_password)
        gate.password1 = hashed
        gate.password2 = hashed
        gate.password3 = hashed
        gate.save()
        messages.success(request, "Password updated")
        return redirect('account_security')
    return render(request, 'main/account_security.html')

# ---------- Admin Danger - FIXED: was deleting ALL users ----------

@login_required
@user_passes_test(lambda u: u.is_staff)
def dlete(request):
    # Old code: logged_in_users.delete() deleted EVERY profile on POST
    # Now: only deletes one user if ?id= passed, and only staff
    if request.method == 'POST':
        uid = request.POST.get('user_id')
        if uid:
            User.objects.filter(id=uid).delete()
            messages.success(request, 'Student deleted successfully.')
            return redirect('dlete')
    logged_in_users = UserProfile.objects.select_related('user').all()
    return render(request, 'main/dlete.html', {'logged_in_users': logged_in_users})

def cache_set_view(request):
    cache.set('my_key', 'Hello from Redis!', timeout=60)
    return JsonResponse({'message': 'Value cached!'})

def cache_get_view(request):
    value = cache.get('my_key')
    if value:
        return JsonResponse({'cached_value': value})
    return JsonResponse({'error': 'No cached value found'}, status=404)

# ---------- Search / Marks ----------

def search_results(request):
    q = request.GET.get('q', '').strip()
    ranked_data = ranked_entries()
    results = [s for s in ranked_data if q.lower() in s['student_name'].lower()] if q else ranked_data

    rsults = Entry.objects.filter(student_name__icontains=q) if q else Entry.objects.none()
    chart_data = None
    student_name = None
    passed_subjects = failed_subjects = non_recorded_subjects = None
    final_grades = []
    grouped_results = []

    if q and rsults.exists():
        student_name = rsults[0].student_name
        subject_results = Entry.objects.filter(student_name=student_name).select_related('subject').order_by('id')
        rsults = subject_results
        passed_subjects = subject_results.filter(student_mark__gte=50)
        failed_subjects = subject_results.filter(student_mark__lt=50)
        non_recorded_subjects = subject_results.filter(student_mark__isnull=True)
        grouped_results, final_grades = build_grouped_results(subject_results)

        weeks = [0]
        averages = [0]
        cumulative_sum = 0
        count = 0
        marks_list = [e.student_mark for e in subject_results if e.student_mark is not None]
        if marks_list:
            for mark in marks_list:
                cumulative_sum += mark
                count += 1
                weeks.append(count)
                averages.append(round(cumulative_sum / count, 2))
        else:
            weeks = [0, 1]
            averages = [0, 1]
        chart_data = json.dumps({'labels': weeks, 'data': averages})

    context = {
        'results': results, 'query': q, 'rsults': rsults,
        'passed_subjects': passed_subjects, 'failed_subjects': failed_subjects,
        'non': non_recorded_subjects, 'student_name': student_name,
        'chart_data': chart_data, 'final_grades': final_grades,
        'grouped_results': grouped_results,
    }
    return render(request, 'main/search_results.html', context)

def enter_marks(request, subject_id, form_number):
    subject = get_object_or_404(Subject, id=subject_id)
    existing_marks = Entry.objects.filter(subject=subject, form_number=form_number)
    if request.method == 'POST':
        student_names = request.POST.getlist('student_name')
        marks = request.POST.getlist('marks')
        if len(student_names) != len(marks):
            return render(request, 'main/enter_marks.html', {
                'subject': subject, 'form': form_number,
                'error': "Mismatch in number of students and marks",
                'existing_marks': existing_marks
            })
        for name, mark in zip(student_names, marks):
            if name.strip() == '':
                continue
            try:
                m = float(mark)
            except (ValueError, TypeError):
                continue
            if not (0 <= m <= 100):
                continue
            Entry.objects.update_or_create(
                student_name=name.strip(), subject=subject, form_number=form_number,
                defaults={'student_mark': m, 'account': 0}
            )
        return redirect('results')
    return render(request, 'main/enter_marks.html', {
        'subject': subject, 'form': form_number, 'existing_marks': existing_marks,
    })

def analysis(request):
    form_numbers = range(1, 7)
    subjects = Subject.objects.all()
    data = {}
    for form_num in form_numbers:
        data[form_num] = {}
        for subject in subjects:
            entries = Entry.objects.filter(subject=subject, form_number=form_num).select_related('subject').order_by('-id')[:200]
            data[form_num][subject] = entries
    return render(request, 'main/analysis.html', {'form_numbers': form_numbers, 'subjects': subjects, 'data': data})

# ---------- Files / PDFs / Videos ----------

def pdf_list(request):
    files = Document.objects.filter(file__iendswith='.pdf')
    return render(request, 'main/z.html', {'files': files})

def search_pdfs(request):
    query = request.GET.get('q', '')
    files = Document.objects.filter(file__icontains=query) if query else Document.objects.all()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'main/ab.html', {'files': files})
    return render(request, 'main/z.html', {'files': files, 'query': query})

def serch_pdfs(request):
    query = request.GET.get('q', '')
    videos = Video.objects.filter(title__icontains=query) if query else Video.objects.all()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'main/ac.html', {'videos': videos})
    return render(request, 'main/z.html', {'videos': videos, 'query': query})

def df_list(request):
    files = Document.objects.filter(file__iendswith='.pdf')
    return render(request, 'main/show_files.html', {'files': files})

def f_list(request):
    files = Document.objects.filter(file__iendswith='.pdf')
    return render(request, 'main/show_files.html', {'files': files})

def search_dfs(request):
    query = request.GET.get('q', '')
    files = UploadedFile.objects.filter(file__icontains=query) if query else UploadedFile.objects.all()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'main/qa.html', {'files': files})
    return render(request, 'main/res.html', {'files': files, 'query': query})

def search_fs(request):
    query = request.GET.get('q', '')
    student_name = Entry.objects.filter(student_name__icontains=query) if query else Entry.objects.all()
    form_number = Entry.objects.filter(form_number__icontains=query) if query else Entry.objects.all()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'main/qaw.html', {'student_name': student_name, 'form_number': form_number})
    return render(request, 'main/ranking.html', {'student_name': student_name, 'form_number': form_number, 'query': query})

# --- BOOKHUB ---
def books_view(request):
    if request.GET.get('action') == 'download':
        pk = request.GET.get('id')
        try:
            doc = Document.objects.get(pk=pk)
        except Document.DoesNotExist:
            return HttpResponse("Book not found", status=404)

        url = str(doc.file.url) if hasattr(doc.file, 'url') else str(doc.file)
        allowed = ['gutenberg.org', 'openstax.org', 'openlibrary.org', 'archive.org', 'who.int', 'siyavula.com']
        if url.startswith('/media/') or any(d in url for d in allowed):
            try:
                if url.startswith('/media/'):
                    path = os.path.join(settings.MEDIA_ROOT, url.replace('/media/', ''))
                    with open(path, 'rb') as f:
                        data = f.read()
                else:
                    data = requests.get(url, timeout=30, headers={'User-Agent': 'Mozilla/5.0'}).content
            except Exception:
                return HttpResponse("Could not download, try again", status=500)
            response = HttpResponse(data, content_type='application/pdf')
            safe = "".join(c for c in str(doc.file) if c.isalnum() or c in (' ', '-', '_', '.')).strip()
            response['Content-Disposition'] = f'attachment; filename="{safe}"'
            return response
        return HttpResponse("Not from a free source", status=403)

    q = request.GET.get('q', '')
    cat = request.GET.get('cat', '')
    files = Document.objects.all()
    if q:
        files = files.filter(file__icontains=q)
    if cat:
        files = files.filter(file__icontains=cat)

    google_results = []
    if q and not files.exists():
        try:
            data = requests.get(f"https://www.googleapis.com/books/v1/volumes?q={q}&maxResults=10", timeout=10).json()
            for item in data.get('items', []):
                info = item.get('volumeInfo', {})
                access = item.get('accessInfo', {})
                if access.get('pdf', {}).get('isAvailable'):
                    google_results.append({
                        'title': info.get('title'),
                        'author': ', '.join(info.get('authors', [])),
                        'cover': info.get('imageLinks', {}).get('thumbnail', ''),
                    })
        except Exception:
            pass

    return render(request, 'main/books.html', {
        'files': files, 'google_results': google_results, 'q': q, 'cat': cat,
        'categories': [
            ('textbook', 'School Textbooks'),
            ('novel', 'Novels'),
            ('religious', 'Religious'),
            ('health', 'Health Assisting'),
            ('motivating', 'Motivating'),
        ]
    })

# ---------- Homework ----------

def make_homework_pdf(hw):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import cm
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    y = 800
    p.setFont("Helvetica-Bold", 18)
    p.drawString(2*cm, y, hw.title[:80]); y -= 30
    p.setFont("Helvetica", 12)
    teacher_name = hw.teacher.username if hw.teacher else "Teacher"
    p.drawString(2*cm, y, f"Subject: {hw.subject} | Grade: {hw.grade} | Due: {hw.due_date}"); y -= 30
    p.drawString(2*cm, y, f"Teacher: {teacher_name}"); y -= 40
    p.setFont("Helvetica-Bold", 13)
    p.drawString(2*cm, y, "Instructions:"); y -= 20
    p.setFont("Helvetica", 12)
    for line in (hw.instructions or "").splitlines():
        if y < 60:
            p.showPage(); y = 800; p.setFont("Helvetica", 12)
        p.drawString(2*cm, y, line[:90]); y -= 18
    y -= 20
    p.setFont("Helvetica-Bold", 13)
    p.drawString(2*cm, y, "Questions:"); y -= 20
    p.setFont("Helvetica", 12)
    for i, qline in enumerate((hw.questions or "").splitlines(), 1):
        if y < 60:
            p.showPage(); y = 800; p.setFont("Helvetica", 12)
        p.drawString(2*cm, y, f"{i}. {qline[:85]}"); y -= 22
    p.showPage(); p.save()
    buffer.seek(0)
    return buffer.getvalue()

@login_required
def create_homework(request):
    if request.method == 'POST':
        # FIXED: old code crashed if due_date empty / title missing
        title = request.POST.get('title', '').strip()
        if not title:
            messages.error(request, 'Title is required.')
            return render(request, 'main/create_homework.html')
        due = request.POST.get('due_date') or None
        hw = Homework.objects.create(
            teacher=request.user,
            title=title,
            subject=request.POST.get('subject', 'Mathematics'),
            grade=request.POST.get('grade', 'Form 1'),
            instructions=request.POST.get('instructions', ''),
            questions=request.POST.get('questions', ''),
            due_date=due,
        )
        # If teacher uploaded PDF, keep it - don't overwrite
        if not request.FILES.get('pdf_file'):
            pdf_data = make_homework_pdf(hw)
            filename = f"{hw.title.replace(' ', '_')}.pdf"
            hw.pdf_file.save(filename, ContentFile(pdf_data))
            hw.save()
        else:
            hw.pdf_file = request.FILES['pdf_file']
            hw.save()
        messages.success(request, 'Homework created!')
        return redirect('homework_list')
    return render(request, 'main/create_homework.html')

def homework_list(request):
    homeworks = Homework.objects.select_related('teacher').all().order_by('-created_at')
    return render(request, 'main/homework_list.html', {'homeworks': homeworks})
