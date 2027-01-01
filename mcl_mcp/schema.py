"""Minimal JSON Schema validator for the subset the MCL tools publish (standard library only).

Supported keywords: type (object, array, string, integer, number, boolean, null, or a list of them),
properties, required, additionalProperties (false or absent), items, minItems, maxItems, uniqueItems,
enum, minLength, maxLength, pattern, minimum, maximum, anyOf. Any other keyword in a schema is a
programming error and raises at import time through check_schema(), so a published schema can never
promise more than this validator enforces.
"""
import re

SUPPORTED = {'type', 'properties', 'required', 'additionalProperties', 'items', 'minItems', 'maxItems', 'uniqueItems',
             'enum', 'minLength', 'maxLength', 'pattern', 'minimum', 'maximum', 'anyOf', 'description', 'title', '$schema'}


class SchemaError(ValueError):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field


def check_schema(s):
    """Raise if a schema uses a keyword the validator does not enforce."""
    unknown = set(s) - SUPPORTED
    if unknown:
        raise RuntimeError(f'unsupported schema keywords: {sorted(unknown)}')
    for sub in (s.get('properties') or {}).values():
        check_schema(sub)
    if isinstance(s.get('items'), dict):
        check_schema(s['items'])
    for sub in s.get('anyOf', []):
        check_schema(sub)


def _is(t, v):
    if t == 'object':
        return isinstance(v, dict)
    if t == 'array':
        return isinstance(v, list)
    if t == 'string':
        return isinstance(v, str)
    if t == 'integer':
        return isinstance(v, int) and not isinstance(v, bool)
    if t == 'number':
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == 'boolean':
        return isinstance(v, bool)
    if t == 'null':
        return v is None
    raise RuntimeError(f'unknown type {t}')


def validate(s, v, field=None):
    """Raise SchemaError (with the top-level field name when known) if v does not conform to s."""
    if 'anyOf' in s:
        for sub in s['anyOf']:
            try:
                validate(sub, v, field)
                break
            except SchemaError:
                continue
        else:
            raise SchemaError('value matches none of the allowed shapes', field)
    t = s.get('type')
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_is(x, v) for x in types):
            raise SchemaError(f'must be of type {"/".join(types)}', field)
    if 'enum' in s and v not in s['enum']:
        raise SchemaError('value not allowed', field)
    if isinstance(v, str):
        if len(v) < s.get('minLength', 0) or ('maxLength' in s and len(v) > s['maxLength']):
            raise SchemaError(f"string length out of range (allowed {s.get('minLength', 0)}..{s.get('maxLength', 'any')})", field)
        if 'pattern' in s and not re.search(s['pattern'], v):
            raise SchemaError('string does not match the required pattern', field)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if ('minimum' in s and v < s['minimum']) or ('maximum' in s and v > s['maximum']):
            raise SchemaError(f"number out of range (allowed {s.get('minimum', 'any')}..{s.get('maximum', 'any')})", field)
    if isinstance(v, list):
        if len(v) < s.get('minItems', 0) or ('maxItems' in s and len(v) > s['maxItems']):
            raise SchemaError('wrong number of items', field)
        if s.get('uniqueItems') and len({repr(x) for x in v}) != len(v):
            raise SchemaError('items must be unique', field)
        if isinstance(s.get('items'), dict):
            for x in v:
                validate(s['items'], x, field)
    if isinstance(v, dict):
        props = s.get('properties') or {}
        for k in s.get('required', []):
            if k not in v:
                raise SchemaError('missing required field', k if field is None else field)
        if s.get('additionalProperties') is False:
            for k in v:
                if k not in props:
                    raise SchemaError('unknown field', None if field is not None else '(unknown)')
        for k, sub in props.items():
            if k in v:
                validate(sub, v[k], k if field is None else field)
