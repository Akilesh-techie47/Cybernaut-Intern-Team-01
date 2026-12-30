"""Deterministic, review-only candidate scoring. No model or network calls."""
import re
import unicodedata

STOP_EN = {'a', 'an', 'the', 'of', 'to', 'in', 'for', 'and', 'with'}
TA_SUFFIXES = ('ங்களிலிருந்து', 'ங்களையும்', 'ங்களை', 'ங்களின்', 'களை', 'த்தில்', 'இன்')


def normalize(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def tokens(value):
    # Preserve combining marks, including Tamil vowel signs.
    cleaned = ''.join(c if unicodedata.category(c)[0] in 'LMN' else ' ' for c in normalize(value))
    return cleaned.split()


def english_stem(word):
    # Conservative inflection handling; deliberately avoids synonym inference.
    if not re.fullmatch('[a-z]+', word):
        return word
    if len(word) > 4 and word.endswith('ies'):
        word = word[:-3] + 'y'
    elif len(word) > 4 and word.endswith('s') and not word.endswith(('ss', 'us', 'is')):
        word = word[:-1]
    if len(word) > 5 and word.endswith('ing'):
        word = word[:-3]
    elif len(word) > 4 and word.endswith('ed'):
        word = word[:-2]
    if len(word) > 4 and word.endswith('e'):
        word = word[:-1]
    return word


def stem(word, language):
    if language == 'en':
        return english_stem(word)
    if language == 'ta':
        for suffix in TA_SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                return word[:-len(suffix)]
    return word


def similarity(left, right, language):
    a, b = normalize(left), normalize(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    x, y = set(tokens(a)), set(tokens(b))
    if language == 'en':
        x, y = x - STOP_EN, y - STOP_EN
    if not x or not y:
        return 0.0
    raw = len(x & y) / len(x | y)
    sx, sy = {stem(w, language) for w in x}, {stem(w, language) for w in y}
    inflected = len(sx & sy) / len(sx | sy)
    # Partial word overlap is weaker evidence than a full normalized phrase.
    return min(0.9, max(raw, inflected * 0.9))


def best_pair(left, right, language):
    best = (0.0, None)
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            score = similarity(a, b, language)
            if score > best[0]:
                best = (score, [i, j])
    return best


def features(value):
    if not isinstance(value, dict):
        raise ValueError('Invalid features')
    for key in ('en', 'ta', 'transliterations', 'verbs', 'prerequisites'):
        items = value.get(key, [])
        if (not isinstance(items, list) or len(items) > 12
                or any(not isinstance(s, str) or len(s) > 300 for s in items)):
            raise ValueError('Invalid feature list')
    context = value.get('context', {})
    if not isinstance(context, dict) or set(context) - {'subject','curriculum','version','grade'} or any(
            not isinstance(v, str) or len(v) > 150 for v in context.values()):
        raise ValueError('Invalid curriculum context')
    localized = value.get('localized', {})
    languages = {'hi', 'te', 'ml', 'kn', 'bn', 'mr', 'gu'}
    if not isinstance(localized, dict) or set(localized) - languages:
        raise ValueError('Invalid localized languages')
    for items in localized.values():
        if (not isinstance(items, list) or len(items) > 10
                or any(not isinstance(s, str) or len(s) > 120 for s in items)):
            raise ValueError('Invalid localized labels')
    refs = value.get('source_refs', [])
    if (not isinstance(refs, list) or len(refs) > 12
            or any(not isinstance(s, str) or len(s) > 650 for s in refs)):
        raise ValueError('Invalid source references')
    for key in ('stage', 'strand'):
        if not isinstance(value.get(key, ''), str) or len(value.get(key, '')) > 150:
            raise ValueError('Invalid feature')
    return value


def structured_matches(query, candidates, target_context=None):
    query = features(query)
    if target_context is not None:
        required = {'subject','curriculum','version','grade'}
        if (not isinstance(target_context, dict) or set(target_context) != required
                or any(not isinstance(v, str) or not v or len(v) > 150 for v in target_context.values())):
            raise ValueError('Invalid target scope')
    rows, seen = [], set()
    for candidate in candidates:
        if not isinstance(candidate, dict) or type(candidate.get('id')) is not int or candidate['id'] in seen:
            raise ValueError('Invalid candidate')
        seen.add(candidate['id'])
        item = features(candidate.get('features'))
        qc, ic = query.get('context', {}), item.get('context', {})
        if target_context and any(normalize(ic.get(k, '')) != normalize(v) for k, v in target_context.items()):
            continue
        if qc.get('subject') and ic.get('subject') and normalize(qc['subject']) != normalize(ic['subject']):
            continue
        lexical, pairs = {}, {}
        for lang in ('en', 'ta'):
            lexical[lang], pairs[lang] = best_pair(query.get(lang, []), item.get(lang, []), lang)
        localized_scores, localized_pairs = {}, {}
        for lang in sorted(set(query.get('localized', {})) | set(item.get('localized', {}))):
            localized_scores[lang], localized_pairs[lang] = best_pair(
                query.get('localized', {}).get(lang, []), item.get('localized', {}).get(lang, []), lang)
        # Transliteration is supplied by a curator. Never invent a transliteration.
        cross = [
            best_pair(query.get('transliterations', []), item.get('transliterations', []), 'roman'),
            best_pair(query.get('transliterations', []), item.get('en', []), 'roman'),
            best_pair(query.get('en', []), item.get('transliterations', []), 'roman'),
        ]
        translit = max(score for score, _ in cross)
        signals = {'en': lexical['en'], 'ta': lexical['ta'], 'transliteration': translit * 0.85}
        signals.update({lang: score for lang, score in localized_scores.items()})
        base = max(signals.values())
        winners = [key for key, value in signals.items() if value == base and value > 0]
        strand = float(bool(query.get('strand') and item.get('strand')
                            and normalize(query['strand']) == normalize(item['strand'])))
        verbs, _ = best_pair(query.get('verbs', []), item.get('verbs', []), 'en')
        prereq, _ = best_pair(query.get('prerequisites', []), item.get('prerequisites', []), 'en')
        # Context can only modestly increase an already anchored lexical match.
        gate = (1 - base) if base >= 0.2 else 0
        contributions = {'lexical': base, 'strand': gate * 0.05 * strand,
                         'verbs': gate * 0.05 * verbs, 'verified_prerequisites': gate * 0.05 * prereq}
        score = min(1, sum(contributions.values()))
        rows.append({'id': candidate['id'], 'score': round(score, 4),
                     'explanation': {'method_version': 'features-v3', 'language_scores': {**lexical, **localized_scores},
                        'localized_alias_indices': localized_pairs,
                        'shared_source_reference': bool(set(query.get('source_refs', [])) & set(item.get('source_refs', []))),
                        'transliteration_score': translit, 'language_alias_indices': pairs,
                        'transliteration_pairs': [indices for _, indices in cross],
                        'lexical_signals': signals, 'strongest_signals': winners,
                        'context': {'strand': strand, 'verbs': verbs, 'verified_prerequisites': prereq},
                        'contributions': {k: round(v, 4) for k, v in contributions.items()},
                        'source_context': qc, 'target_context': ic, 'interdisciplinary_review': False, 'source_stage': query.get('stage', ''), 'target_stage': item.get('stage', '')}})
    rows.sort(key=lambda r: (-r['score'], r['id']))
    for row in rows:
        row['confidence'] = 'low' if row['score'] < 0.35 else 'review'
    if len(rows) > 1 and rows[0]['score'] >= 0.35:
        for row in rows:
            if rows[0]['score'] - row['score'] < 0.05:
                row['confidence'] = 'ambiguous'
    return rows[:3]


def interdisciplinary_flags(query, candidates, target_context):
    # Explicit intent is never a similarity score or an equivalence.
    if not target_context or not isinstance(query, dict):
        return []
    source_subject = normalize(query.get('context', {}).get('subject', ''))
    result = []
    for candidate in candidates:
        if candidate.get('intentional_interdisciplinary') is not True:
            continue
        context = candidate.get('features', {}).get('context', {})
        if (source_subject and context.get('subject') and
                normalize(context['subject']) != source_subject and
                all(normalize(context.get(k, '')) == normalize(v) for k,v in target_context.items())):
            result.append({'id':candidate['id'], 'review_required':True,
                           'reason':'Different subject; contextual review only'})
    return result[:3]
