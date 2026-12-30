"""Original reading activities for the isolated mentor demo."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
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
    return render(request, 'bridge/demo_material.html', {
        **language_context(request), 'resource': resource, 'goal': goal,
        'example': example, 'exercise': exercise, 'answer': answer,
    })
