from django import template
from django.utils.html import format_html
from bridge.learning_locales import INDEX, QUESTIONS, REASONS, TITLES

register = template.Library()


def field(obj, name, default=''):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def synthetic(concept):
    if isinstance(concept, dict):
        return concept.get('synthetic', False)
    return concept.curriculum.synthetic


def span(value, language):
    return format_html('<span lang="{}">{}</span>', language, value)


@register.simple_tag
def learning_title(concept, language):
    title = field(concept, 'title_en')
    key = (field(concept, 'code'), title)
    if synthetic(concept) and language in INDEX and key in TITLES:
        return span(TITLES[key][INDEX[language]], language)
    localized = field(concept, 'localized_titles', {})
    if isinstance(localized, dict) and language in localized:
        return span(localized[language], language)
    if language == 'ta' and field(concept, 'title_ta'):
        return span(field(concept, 'title_ta'), 'ta')
    return span(title, 'en')


@register.simple_tag
def learning_question(question, language):
    key = (question.concept.code, question.prompt_en)
    if question.concept.curriculum.synthetic and language in INDEX and key in QUESTIONS:
        return span(QUESTIONS[key][INDEX[language]], language)
    if language == 'ta' and question.prompt_ta:
        return span(question.prompt_ta, 'ta')
    return span(question.prompt_en, 'en')


@register.simple_tag
def learning_reason(reason, concept, language):
    if synthetic(concept) and language in INDEX:
        for prefix, translations in REASONS.items():
            if reason == prefix or reason.startswith(prefix + '. Evidence questions '):
                suffix = reason[len(prefix):]
                if suffix:
                    from bridge.templatetags.bridge_labels import tr
                    label = tr('Evidence questions', language)
                    ids = suffix.removeprefix('. Evidence questions ')
                    return format_html('{} Â· {} {}', span(translations[INDEX[language]], language), label, ids)
                return span(translations[INDEX[language]], language)
    return span(reason, 'en')


@register.simple_tag
def learning_gap_reason(concept, language):
    from bridge.services import evidence_reason
    if concept['evidence_status'] == 'secure':
        return span('', 'en')
    return learning_reason(evidence_reason(concept), concept, language)

@register.simple_tag
def learning_summary(outcome, language):
    localized = field(outcome, 'localized_summaries', {})
    if isinstance(localized, dict) and language in localized:
        return span(localized[language], language)
    if language == 'ta' and field(outcome, 'summary_ta'):
        return span(field(outcome, 'summary_ta'), 'ta')
    return span(field(outcome, 'summary_en'), 'en')
