from django.urls import include, path
from django.contrib.auth.views import LogoutView
from django.views.generic import TemplateView
from bridge.middleware import LocalizedLoginView
from bridge.resource_library import library, resource_review, theme
from bridge.private_resources import download, pdf_content, read_pdf
from bridge.open_workbook import open_workbook_content, read_open_workbook
from bridge.resource_ingest import ingest
from bridge.drive_classify import classify
from bridge.demo_materials import read_demo_material, read_grade7_maths
from bridge import public_pages
from bridge import pages
from bridge import health, catalogue_pages, catalogue_reference_pages
from bridge.import_pages import import_page
from bridge.india_pages import india_catalogue, review_india_scope

urlpatterns = [
    path('start-here', pages.student_journey, name='student-journey'),
    path('student-demo', public_pages.student_demo, name='student-demo'),
    path('theme', theme, name='theme'),
    path('library/import', ingest, name='resource-ingest'),
    path('library', library, name='resource-library'),
    path('library/publishers', TemplateView.as_view(template_name='bridge/publisher_directory_page.html'),
         name='publisher-directory'),
    path('library/grade-7-maths/read', read_grade7_maths, name='read-grade7-maths'),
    path('library/open-workbook', read_open_workbook, name='read-open-workbook'),
    path('library/open-workbook/pdf', open_workbook_content, name='open-workbook-content'),
    path('library/<int:pk>/read-demo', read_demo_material, name='resource-read-demo'),
    path('library/<int:pk>/classify-drive', classify, name='drive-classify'),
    path('library/<int:pk>/download', download, name='resource-download'),
    path('library/<int:pk>/read', read_pdf, name='resource-read-pdf'),
    path('library/<int:pk>/pdf-content', pdf_content, name='resource-pdf-content'),
    path('library/<int:pk>/review', resource_review, name='resource-review'),
    path('india/scope/<int:pk>/review', review_india_scope, name='india-scope-review'),
    path('india', india_catalogue, name='india-catalogue'),
    path('catalogue/outcomes/<int:pk>/reference', catalogue_reference_pages.reference_action, name='catalogue-reference'),
    path('catalogue', catalogue_pages.catalogue, name='catalogue'),
    path('catalogue/outcomes/<int:pk>/review', catalogue_pages.outcome_review, name='catalogue-outcome-review'),
    path('catalogue/comparison-review', catalogue_pages.comparison_review, name='catalogue-comparison-review'),
    path('catalogue/compare', catalogue_pages.compare, name='catalogue-compare'),
    path('catalogue/coverage', catalogue_pages.coverage, name='catalogue-coverage'),
    path('catalogue/import', catalogue_pages.edit, name='catalogue-import'),
    path('catalogue/<int:pk>', catalogue_pages.detail, name='catalogue-detail'),
    path('catalogue/<int:pk>/revise', catalogue_pages.revise, name='catalogue-revise'),
    path('catalogue/<int:pk>/review', catalogue_pages.edit, name='catalogue-review'),
    path('favicon.ico', health.favicon),
    path('health/live', health.live),
    path('health/ready', health.ready),
    path('api/', include('bridge.urls')),
    path('', public_pages.home, name='dashboard'),
    path('register', public_pages.register, name='register'),
    path('registration-done', public_pages.registration_done, name='registration-done'),
    path('try', public_pages.guest_activity, name='guest-activity'),
    path('login', LocalizedLoginView.as_view(template_name='bridge/login.html'), name='login'),
    path('logout', LogoutView.as_view(), name='logout'),
    path('language', pages.language, name='language'),
    path('transfers/<int:pk>/print', pages.gap_print, name='gap-print'),
    path('transfers/<int:pk>', pages.transfer_page, name='transfer-page'),
    path('action', pages.action, name='action'),
    path('curriculum-imports', import_page, name='curriculum-imports'),
    path('curriculum-imports/<int:pk>', import_page, name='curriculum-import-detail'),
]
