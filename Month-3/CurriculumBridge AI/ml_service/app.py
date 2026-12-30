import hmac
import os
import re
import networkx as nx
from flask import Flask, jsonify, request


from .matching import structured_matches, interdisciplinary_flags


def create_app(token=None):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 128 * 1024
    secret = token if token is not None else os.environ.get('CB_ML_TOKEN', '')
    if not secret:
        raise RuntimeError('CB_ML_TOKEN is required')

    @app.before_request
    def authorize():
        supplied = request.headers.get('Authorization', '')
        if not hmac.compare_digest(supplied.encode(), ('Bearer ' + secret).encode()):
            return jsonify(error='Unauthorized'), 401

    @app.get('/health')
    def health():
        return jsonify(status='ok')

    @app.post('/ml/plan')
    def plan():
        data = request.get_json(silent=True)
        try:
            concepts, edges = data['concepts'], data['edges']
            if not isinstance(concepts, list) or not isinstance(edges, list) or len(concepts) > 500 or len(edges) > 2000:
                raise ValueError
            statuses = {}
            for c in concepts:
                if type(c['id']) is not int or c['id'] in statuses or c['status'] not in ('secure', 'practice', 'untested', 'review'):
                    raise ValueError
                statuses[c['id']] = c['status']
            graph = nx.DiGraph()
            graph.add_nodes_from(statuses)
            for a, b in edges:
                if type(a) is not int or type(b) is not int or a not in statuses or b not in statuses:
                    raise ValueError
                graph.add_edge(a, b)
            order = list(nx.lexicographical_topological_sort(graph))
        except (KeyError, TypeError, ValueError, nx.NetworkXUnfeasible):
            return jsonify(error='Invalid concepts or cyclic dependencies'), 400
        return jsonify(items=[{'id': i, 'action': 'practice' if statuses[i] == 'practice' else 'assess', 'prerequisites': sorted(graph.predecessors(i))} for i in order if statuses[i] != 'secure'], preview=True)

    @app.post('/ml/match')
    def match():
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify(error='Invalid input'), 400
        query, candidates = data.get('query'), data.get('candidates')
        if data.get('mode') == 'structured':
            if not isinstance(candidates, list) or len(candidates) > 500:
                return jsonify(error='Invalid input'), 400
            try:
                matches = structured_matches(query, candidates, data.get('target_context'))
                flags = interdisciplinary_flags(query, candidates, data.get('target_context'))
            except (TypeError, ValueError, KeyError):
                return jsonify(error='Invalid structured input'), 400
            return jsonify(method='structured features v3', review_required=True, matches=matches, interdisciplinary_review=flags)
        if not isinstance(query, str) or len(query) > 300 or not isinstance(candidates, list) or len(candidates) > 500:
            return jsonify(error='Invalid input'), 400
        words = lambda s: set(re.findall(r'[\w\u0B80-\u0BFF]+', s.casefold()))
        q = words(query)
        results = []
        for c in candidates:
            if not isinstance(c, dict) or type(c.get('id')) is not int or not isinstance(c.get('text'), str) or len(c['text']) > 300:
                return jsonify(error='Invalid candidate'), 400
            w = words(c['text'])
            results.append({'id': c['id'], 'score': len(q & w) / len(q | w) if q | w else 0})
        return jsonify(method='keyword baseline', review_required=True, matches=sorted(results, key=lambda r: (-r['score'], r['id']))[:3])

    return app


if __name__ == '__main__':
    create_app().run(host='127.0.0.1', port=5100, debug=False)
