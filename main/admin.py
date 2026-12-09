from django.contrib import admin
from django.urls import path, reverse
from django.utils.html import format_html
from django.shortcuts import redirect
from django.contrib import messages
from django.core.files.base import ContentFile
import requests
import io

from .models import Entry, Document, Homework

@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    list_display = ('student_name', 'student_mark', 'form_number', 'subject', 'account', 'friends')
    def friends(self, obj):
        url = reverse('login')
        return format_html('<a href="{}">ENTRIES</a>', url)
    friends.short_description = 'ENTRIES'

@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('file_name', 'file', 'view_book', 'download_link')
    search_fields = ('file',)
    change_list_template = 'admin/change_list.html'  # adds the button

    # --- ONE CLICK BUTTON LOGIC ---
    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path('download-all-free-books/', self.admin_site.admin_view(self.download_all_free), name='download_all_free_books'),
        ]
        return custom + urls

    def download_all_free(self, request):
        # 1. FREE BOOKS LIST - Google Books API + Gutenberg + OpenStax
        # These are all confirmed FREE / Public Domain
        free_books = [
            # (filename for category, pdf_url)
            ("textbook_Biology_2e.pdf", "https://assets.openstax.org/oscms-prodcms/media/documents/Biology_2e_-_WEB.pdf"),
            ("textbook_College_Physics.pdf", "https://assets.openstax.org/oscms-prodcms/media/documents/College_Physics-WEB.pdf"),
            ("textbook_Anatomy_Physiology.pdf", "https://assets.openstax.org/oscms-prodcms/media/documents/Anatomy_and_Physiology_2e_-_WEB.pdf"),
            ("novel_Pride_and_Prejudice.pdf", "https://www.gutenberg.org/cache/epub/1342/pg1342.pdf"),
            ("novel_Oliver_Twist.pdf", "https://www.gutenberg.org/cache/epub/730/pg730.pdf"),
            ("novel_Jane_Eyre.pdf", "https://www.gutenberg.org/cache/epub/1260/pg1260.pdf"),
            ("novel_Sherlock_Holmes.pdf", "https://www.gutenberg.org/cache/epub/1661/pg1661.pdf"),
            ("religious_King_James_Bible.pdf", "https://www.gutenberg.org/cache/epub/10/pg10.pdf"),
            ("religious_As_A_Man_Thinketh.pdf", "https://www.gutenberg.org/cache/epub/4507/pg4507.pdf"),
            ("motivating_Think_and_Grow_Rich.pdf", "https://www.gutenberg.org/cache/epub/64317/pg64317.pdf"),
            ("health_First_Aid_WHO.pdf", "https://iris.who.int/bitstream/handle/10665/272385/9789241513087-eng.pdf"),
        ]

        # 2. ALSO AUTO-FETCH FROM GOOGLE BOOKS API - free only
        try:
            for query in ['free textbook', 'free novel', 'free bible', 'free health guide']:
                r = requests.get(f"https://www.googleapis.com/books/v1/volumes?q={query}&maxResults=5").json()
                for item in r.get('items', []):
                    access = item.get('accessInfo', {})
                    pdf_link = access.get('pdf', {}).get('acsTokenLink')
                    if access.get('pdf', {}).get('isAvailable') and pdf_link:
                        title = item.get('volumeInfo', {}).get('title', 'book').replace(' ', '_')
                        free_books.append((f"novel_{title}.pdf", pdf_link))
        except:
            pass

        added = 0
        skipped = 0
        for filename, pdf_url in free_books:
            # Skip if already downloaded - so one click doesn't duplicate
            if Document.objects.filter(file__icontains=filename).exists():
                skipped += 1
                continue
            try:
                pdf_data = requests.get(pdf_url, timeout=30, headers={'User-Agent': 'Mozilla/5.0'}).content
                if len(pdf_data) < 1000:  # not a real PDF
                    continue
                doc = Document()
                doc.file.save(filename, ContentFile(pdf_data), save=True)
                added += 1
            except:
                continue

        messages.success(request, f'Done! Added {added} new free books, skipped {skipped} already downloaded. Go to /books/ to see them.')
        return redirect('admin:main_document_changelist')

    def file_name(self, obj):
        return str(obj.file).split('/')[-1]
    file_name.short_description = 'Book Name'

    def view_book(self, obj):
        url = reverse('books')
        return format_html('<a href="{}?q={}">VIEW ON SITE</a>', url, str(obj.file))
    view_book.short_description = 'View'

    def download_link(self, obj):
        url = reverse('books')
        return format_html('<a href="{}?action=download&id={}">⬇ DOWNLOAD</a>', url, obj.id)
    download_link.short_description = 'Download'

# ================= HOMEWORK - TYPE OR UPLOAD =================

def make_homework_pdf(hw):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import cm
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    y = 800
    p.setFont("Helvetica-Bold", 18)
    p.drawString(2*cm, y, hw.title or "Homework"); y -= 30
    p.setFont("Helvetica", 12)
    p.drawString(2*cm, y, f"Subject: {hw.subject} | Grade: {hw.grade} | Due: {hw.due_date}"); y -= 30
    p.drawString(2*cm, y, f"Teacher: {hw.teacher.username}"); y -= 40

    if hw.instructions:
        p.setFont("Helvetica-Bold", 13)
        p.drawString(2*cm, y, "Instructions:"); y -= 20
        p.setFont("Helvetica", 12)
        for line in hw.instructions.splitlines():
            p.drawString(2*cm, y, line[:90]); y -= 18
        y -= 20

    if hw.questions:
        p.setFont("Helvetica-Bold", 13)
        p.drawString(2*cm, y, "Questions:"); y -= 20
        p.setFont("Helvetica", 12)
        for i, q in enumerate(hw.questions.splitlines(), 1):
            if y < 60:
                p.showPage(); y = 800
                p.setFont("Helvetica", 12)
            p.drawString(2*cm, y, f"{i}. {q[:90]}"); y -= 22
    p.showPage(); p.save()
    buffer.seek(0)
    return buffer.getvalue()

@admin.register(Homework)
class HomeworkAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'grade', 'teacher', 'due_date', 'created_at')
    list_filter = ('subject', 'grade', 'due_date')
    search_fields = ('title', 'subject', 'questions')
    ordering = ('-created_at',)

    fieldsets = (
        ('Homework Info', {
            'fields': ('title', 'subject', 'grade', 'teacher', 'due_date')
        }),
        ('Option 1: Type it - PDF will be auto-made', {
            'fields': ('instructions', 'questions'),
            'description': 'Fill this if you want Admin to make the PDF for you. Leave PDF empty below.',
        }),
        ('Option 2: Upload your own PDF', {
            'fields': ('pdf_file',),
            'description': 'If you upload here, Admin will KEEP your PDF and will NOT overwrite it.',
        }),
    )

    def save_model(self, request, obj, form, change):
        if not obj.teacher_id:
            obj.teacher = request.user
        super().save_model(request, obj, form, change)

        # ONLY auto-make PDF if teacher did NOT upload one
        if not obj.pdf_file and (obj.questions or obj.instructions):
            pdf_data = make_homework_pdf(obj)
            filename = f"{obj.title.replace(' ', '_')}.pdf"
            obj.pdf_file.save(filename, ContentFile(pdf_data))
            obj.save()
