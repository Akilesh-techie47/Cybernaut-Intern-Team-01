"""Original book pages and the mentor demo's approved reading activities."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import LearningResource
from .pages import language_context


ACTIVITIES = {
    'Fictional fraction practice': (
        'Use a common denominator',
        'You have half a sheet of paper and find another quarter. Divide the whole sheet into four equal parts. A half is two of those parts, so you now have three quarters.',
        'Draw a bar split into six equal boxes. Shade one third, then shade one more sixth. What fraction of the bar is shaded?',
        'One third is two sixths. Adding one sixth makes three sixths, or one half.',
    ),
    'Fictional water investigation': (
        'Observe what changes when water moves',
        'With an adult, put a small amount of water in a cup and mark its level. Pour it into a different shaped cup over a tray. Do not taste the water.',
        'Sketch the shape of the water in each cup. Pour it back into the first cup and compare its level with your mark. Record any spills.',
        'Water takes the shape of its container. If none spilled, the water should return to the first mark. A spill would make the final level lower.',
    ),
    'Fictional community map activities': (
        'Draw and read a map with a key',
        'Draw a three-by-three grid with north at the top. Put a library in the middle, a park one square north of it, and a school one square east of it. Use a different symbol for each place.',
        'Write a map key explaining the three symbols. Give directions from the school to the park in two moves.',
        'From the school, go one square west to the library and one square north to the park.',
    ),
}

GRADE_7_PAGES = (
    ('Read the number line', (
        'Zero separates the positive numbers on its right from the negative numbers on its left. The farther right a number sits, the greater it is.',
        'Imagine five marks labelled −2, −1, 0, 1 and 2, from left to right. −1 is greater than −2 because −1 is one step to its right.',
        'Try comparing −4 and −7 before you turn the page.',
    )),
    ('Move left and right', (
        '−4 is greater than −7. On a number line, move three steps right to go from −7 to −4.',
        'Moving right adds. Moving left subtracts. Start at 2 and move five steps left. Count the landing points: 1, 0, −1, −2, −3. So 2 − 5 = −3.',
        'Now start at −4 and move six steps right. What number do you reach?',
    )),
    ('Cross zero', (
        'From −4, four rightward steps take you to zero. The last two steps take you to 2, so −4 + 6 = 2.',
        'A lift starts at floor −2. It goes up five floors, then down four floors. Write the starting point and both moves as a calculation before you turn the page.',
    )),
    ('Check your reasoning', (
        'The lift reaches floor 3 when it goes up five floors. It then reaches floor −1 when it goes down four floors. The calculation is −2 + 5 − 4 = −1.',
        'Draw your own number line and mark every floor where the lift stops. Explain how the line shows the difference between starting below zero and moving left.',
    )),
)


def render_book(request, *, title, subject, pages):
    page = Paginator(pages, 1).get_page(request.GET.get('page', '1'))
    return render(request, 'bridge/demo_material.html', {
        **language_context(request), 'title': title, 'subject': subject, 'book_page': page,
        'pages': pages, 'turn_back': request.GET.get('turn') == 'back',
    })


@login_required
@never_cache
@require_GET
def read_grade7_maths(request):
    return render_book(request, title='Number line practice', subject='Grade 7 Maths',
                       pages=GRADE_7_PAGES)


def has_demo_material(resource):
    return (settings.SETTINGS_MODULE == 'config.settings_transition_review'
            and resource.title in ACTIVITIES and resource.source_access == 'original'
            and resource.board == 'Fictional River Board' and resource.edition == 'Demo 1'
            and resource.publisher == 'Project demo' and resource.status == 'approved'
            and resource.visibility == 'public')


@login_required
@never_cache
@require_GET
def read_demo_material(request, pk):
    resource = get_object_or_404(LearningResource, pk=pk, status='approved', visibility='public')
    if not has_demo_material(resource):
        raise Http404
    goal, example, exercise, answer = ACTIVITIES[resource.title]
    return render_book(request, title=resource.title,
                       subject=f'{resource.grade} · {resource.subject}',
                       pages=((goal, (example,)), ('Try it', (exercise,)), ('Check your answer', (answer,))))
