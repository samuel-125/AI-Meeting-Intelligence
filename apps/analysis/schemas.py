from __future__ import annotations

from typing import Any


class SchemaValidationError(ValueError):
    pass


ALLOWED_DECISION_STATUSES = {'PROPOSED', 'CONFIRMED', 'REJECTED', 'DEFERRED', 'NEEDS_REVIEW'}
ALLOWED_PRIORITIES = {'LOW', 'MEDIUM', 'HIGH', 'URGENT', 'UNSPECIFIED'}
ALLOWED_ACTION_STATUSES = {'PENDING_REVIEW'}


def _require(cond: bool, msg: str):
    if not cond:
        raise SchemaValidationError(msg)


def _is_str(x):
    return isinstance(x, str)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_analysis_payload(data: Any, *, valid_segment_ids: set[str]) -> dict:
    _require(isinstance(data, dict), 'AI response must be a JSON object.')

    allowed_top = {'summary', 'decisions', 'action_items'}
    _require(set(data.keys()).issubset(allowed_top), 'AI response contains unsupported top-level fields.')
    _require('summary' in data and 'decisions' in data and 'action_items' in data, 'AI response must include summary, decisions, and action_items.')

    summary = data['summary']
    _require(isinstance(summary, dict), 'summary must be an object.')
    for key in ['executive_summary', 'topics', 'key_points', 'decisions_overview', 'action_items_overview', 'unresolved_questions']:
        _require(key in summary, f'summary.{key} is required.')
    _require(_is_str(summary['executive_summary']) and summary['executive_summary'].strip(), 'summary.executive_summary must be a non-empty string.')
    _require(_is_str(summary['decisions_overview']), 'summary.decisions_overview must be a string.')
    _require(_is_str(summary['action_items_overview']), 'summary.action_items_overview must be a string.')
    for list_key in ['topics', 'key_points', 'unresolved_questions']:
        _require(isinstance(summary[list_key], list), f'summary.{list_key} must be a list.')
        for i, item in enumerate(summary[list_key]):
            _require(_is_str(item) and item.strip(), f'summary.{list_key}[{i}] must be a non-empty string.')

    decisions = data['decisions']
    _require(isinstance(decisions, list), 'decisions must be a list.')
    cleaned_decisions = []
    for i, d in enumerate(decisions):
        _require(isinstance(d, dict), f'decisions[{i}] must be an object.')
        required = {'title', 'description', 'status', 'responsible_person', 'speaker_label', 'confidence', 'evidence_segment_ids'}
        _require(required.issubset(d.keys()), f'decisions[{i}] is missing required fields.')
        _require(set(d.keys()).issubset(required), f'decisions[{i}] contains unsupported fields.')
        _require(_is_str(d['title']) and d['title'].strip(), f'decisions[{i}].title must be a non-empty string.')
        _require(_is_str(d['description']), f'decisions[{i}].description must be a string.')
        _require(d['status'] in ALLOWED_DECISION_STATUSES, f'decisions[{i}].status is invalid.')
        _require(_is_str(d['responsible_person']), f'decisions[{i}].responsible_person must be a string.')
        _require(_is_str(d['speaker_label']), f'decisions[{i}].speaker_label must be a string.')
        _require(d['confidence'] is None or (_is_num(d['confidence']) and 0 <= float(d['confidence']) <= 1), f'decisions[{i}].confidence must be null or between 0 and 1.')
        _require(isinstance(d['evidence_segment_ids'], list), f'decisions[{i}].evidence_segment_ids must be a list.')
        seg_ids = []
        for sid in d['evidence_segment_ids']:
            _require(_is_str(sid) and sid in valid_segment_ids, f'decisions[{i}] references invalid transcript segment.')
            seg_ids.append(sid)
        # Force review when ambiguous or missing evidence.
        status = d['status']
        needs_review = status in {'PROPOSED', 'NEEDS_REVIEW'} or len(seg_ids) == 0
        cleaned_decisions.append({
            'title': d['title'].strip(),
            'description': d['description'].strip(),
            'status': status,
            'responsible_person': d['responsible_person'].strip(),
            'speaker_label': d['speaker_label'].strip(),
            'confidence': (float(d['confidence']) if d['confidence'] is not None else None),
            'evidence_segment_ids': seg_ids,
            'needs_review': needs_review,
        })

    actions = data['action_items']
    _require(isinstance(actions, list), 'action_items must be a list.')
    cleaned_actions = []
    for i, a in enumerate(actions):
        _require(isinstance(a, dict), f'action_items[{i}] must be an object.')
        required = {'title', 'description', 'owner_name', 'owner_uncertain', 'due_date', 'due_date_text', 'priority', 'status', 'speaker_label', 'confidence', 'evidence_segment_ids'}
        _require(required.issubset(a.keys()), f'action_items[{i}] is missing required fields.')
        _require(set(a.keys()).issubset(required), f'action_items[{i}] contains unsupported fields.')
        _require(_is_str(a['title']) and a['title'].strip(), f'action_items[{i}].title must be a non-empty string.')
        _require(_is_str(a['description']), f'action_items[{i}].description must be a string.')
        _require(_is_str(a['owner_name']), f'action_items[{i}].owner_name must be a string.')
        _require(isinstance(a['owner_uncertain'], bool), f'action_items[{i}].owner_uncertain must be boolean.')
        _require(a['due_date'] is None or (_is_str(a['due_date']) and a['due_date'].strip()), f'action_items[{i}].due_date must be null or ISO date string.')
        _require(_is_str(a['due_date_text']), f'action_items[{i}].due_date_text must be a string.')
        _require(a['priority'] in ALLOWED_PRIORITIES, f'action_items[{i}].priority is invalid.')
        _require(a['status'] in ALLOWED_ACTION_STATUSES, f'action_items[{i}].status must be PENDING_REVIEW.')
        _require(_is_str(a['speaker_label']), f'action_items[{i}].speaker_label must be a string.')
        _require(a['confidence'] is None or (_is_num(a['confidence']) and 0 <= float(a['confidence']) <= 1), f'action_items[{i}].confidence must be null or between 0 and 1.')
        _require(isinstance(a['evidence_segment_ids'], list), f'action_items[{i}].evidence_segment_ids must be a list.')
        seg_ids = []
        for sid in a['evidence_segment_ids']:
            _require(_is_str(sid) and sid in valid_segment_ids, f'action_items[{i}] references invalid transcript segment.')
            seg_ids.append(sid)
        cleaned_actions.append({
            'title': a['title'].strip(),
            'description': a['description'].strip(),
            'owner_name': a['owner_name'].strip(),
            'owner_uncertain': bool(a['owner_uncertain']),
            'due_date': (a['due_date'].strip() if isinstance(a['due_date'], str) and a['due_date'].strip() else None),
            'due_date_text': a['due_date_text'].strip(),
            'priority': a['priority'],
            'status': 'PENDING_REVIEW',
            'speaker_label': a['speaker_label'].strip(),
            'confidence': (float(a['confidence']) if a['confidence'] is not None else None),
            'evidence_segment_ids': seg_ids,
            'needs_review': True if len(seg_ids) == 0 else True,
        })

    return {
        'summary': {
            'executive_summary': summary['executive_summary'].strip(),
            'topics': [s.strip() for s in summary['topics']],
            'key_points': [s.strip() for s in summary['key_points']],
            'decisions_overview': summary['decisions_overview'].strip(),
            'action_items_overview': summary['action_items_overview'].strip(),
            'unresolved_questions': [s.strip() for s in summary['unresolved_questions']],
        },
        'decisions': cleaned_decisions,
        'action_items': cleaned_actions,
    }


def analysis_json_schema() -> dict:
    # Simplified strict schema for provider structured output.
    return {
        'type': 'object',
        'additionalProperties': False,
        'properties': {
            'summary': {
                'type': 'object',
                'additionalProperties': False,
                'properties': {
                    'executive_summary': {'type': 'string'},
                    'topics': {'type': 'array', 'items': {'type': 'string'}},
                    'key_points': {'type': 'array', 'items': {'type': 'string'}},
                    'decisions_overview': {'type': 'string'},
                    'action_items_overview': {'type': 'string'},
                    'unresolved_questions': {'type': 'array', 'items': {'type': 'string'}},
                },
                'required': ['executive_summary', 'topics', 'key_points', 'decisions_overview', 'action_items_overview', 'unresolved_questions'],
            },
            'decisions': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'additionalProperties': False,
                    'properties': {
                        'title': {'type': 'string'},
                        'description': {'type': 'string'},
                        'status': {'type': 'string', 'enum': sorted(list(ALLOWED_DECISION_STATUSES))},
                        'responsible_person': {'type': 'string'},
                        'speaker_label': {'type': 'string'},
                        'confidence': {'type': ['number', 'null']},
                        'evidence_segment_ids': {'type': 'array', 'items': {'type': 'string'}},
                    },
                    'required': ['title', 'description', 'status', 'responsible_person', 'speaker_label', 'confidence', 'evidence_segment_ids'],
                },
            },
            'action_items': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'additionalProperties': False,
                    'properties': {
                        'title': {'type': 'string'},
                        'description': {'type': 'string'},
                        'owner_name': {'type': 'string'},
                        'owner_uncertain': {'type': 'boolean'},
                        'due_date': {'type': ['string', 'null']},
                        'due_date_text': {'type': 'string'},
                        'priority': {'type': 'string', 'enum': sorted(list(ALLOWED_PRIORITIES))},
                        'status': {'type': 'string', 'enum': ['PENDING_REVIEW']},
                        'speaker_label': {'type': 'string'},
                        'confidence': {'type': ['number', 'null']},
                        'evidence_segment_ids': {'type': 'array', 'items': {'type': 'string'}},
                    },
                    'required': ['title','description','owner_name','owner_uncertain','due_date','due_date_text','priority','status','speaker_label','confidence','evidence_segment_ids'],
                },
            },
        },
        'required': ['summary', 'decisions', 'action_items'],
    }
