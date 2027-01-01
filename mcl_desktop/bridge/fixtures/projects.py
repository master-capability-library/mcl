"""A project where each of the five questions has more than one answer, made with the functions of MCL when the person asks for it.

It is invented and its name says so. The versions are the ones of the invented library. Two of them were "installed" as MCL allows today:
a plan, an ordinary copy of the folder made outside of MCL (here, by this module, inside the folder of the session) and a check. Nobody gave
a permission, because nothing in MCL can, and nobody evaluated anything. The memory stays off. The hours are the ones of the moment when it
was asked for, one second apart, so that the order of the candidates is the one of this file.
"""
import shutil
from datetime import datetime, timedelta, timezone

from mcl_services import ProjectService
from mcl_services.manager import ManagerService

from .. import wire

NAME, ACTOR = 'Ejemplo inventado: revisar un informe', 'user'
NEW, OLD, TWIN, TABLES, GLOSSARY = (('taller-norte', 'revisor-de-citas', '1.1.0'), ('taller-norte', 'revisor-de-citas', '1.0.0'), ('taller-sur', 'revisor-de-citas', '1.0.0'),
                                    ('taller-norte', 'extractor-de-tablas', '2.1.0'), ('taller-norte', 'glosario-del-equipo', '0.9.1'))
STEPS = 60                                                      # seconds: more than the times that the clock is asked


class _Clock:
    def __init__(self):
        self.t = datetime.now(timezone.utc) - timedelta(seconds=STEPS)

    def __call__(self):
        self.t += timedelta(seconds=1)
        return min(self.t, datetime.now(timezone.utc))


def _ids(session):
    """{(collection, folder, version): identifier}, looked for in the library as it is now."""
    found = {(*i['untrusted']['path'].split('/')[:2], i['version']['declared_ref']): i['id'] for i in session.survey()['items']}
    if not all(k in found for k in (NEW, OLD, TWIN, TABLES, GLOSSARY)):
        raise wire.Refused('NO_EXAMPLE', 'the library does not have the versions that the example uses')
    return found


def build(session):
    """Makes the project and returns its identifier. If a step fails, nothing of it stays."""
    ids, clock = _ids(session), _Clock()
    projects = ProjectService(session.projects, session.catalog, now=clock)
    pid = projects.create_project(NAME, ACTOR)['project']['id']
    try:
        _fill(session, projects, pid, ids, clock)
    except Exception:
        projects.delete_project(pid, ACTOR, confirm=True, purge_history=True)
        raise
    return pid


def _fill(session, projects, pid, ids, clock):
    sources, target = session.library.parent, session.place('ejemplo-copiado-a-mano') / pid
    target.mkdir()

    def add(which, reason=None):
        return projects.add_candidate(pid, ids[which], ACTOR, reason=reason)['candidate']['id']

    def decide(candidate, state):
        projects.set_review_state(pid, candidate, state, ACTOR)

    def copied(candidate, which, folder):
        """A plan, a copy made by hand and a check -> (manager, plan, the copy)."""
        collection, name, _ = which
        manager = ManagerService(session.projects, session.catalog, now=clock, content_roots={collection: sources / folder / collection}, target_roots={'ejemplo': target})
        sha = manager.preview_plan(pid, candidate, 'ejemplo', name)['plan_sha256']
        plan = manager.build_plan(pid, candidate, 'ejemplo', name, sha, ACTOR)['plan']['id']
        shutil.copytree(sources / folder / collection / name, target / name)
        manager.verify_install(pid, plan, ACTOR)
        return manager, plan, target / name

    new = add(NEW, 'Señala las citas repetidas, que es lo que falló en el último informe.')
    old = add(OLD, 'Es la que el equipo ya tenía copiada.')
    twin = add(TWIN)
    tables = add(TABLES, 'Para revisar las cifras del anexo.')
    add(GLOSSARY)
    decide(old, 'selected')
    copied(old, OLD, 'sources_old')
    decide(old, 'under_review')                                 # installed and not selected: one says nothing about the other
    decide(new, 'selected')
    decide(twin, 'rejected')
    decide(tables, 'selected')
    manager, plan, copy = copied(tables, TABLES, 'sources')
    with open(copy / 'SKILL.md', 'a', encoding='utf-8', newline='\n') as f:
        f.write('\nUna línea que alguien agregó después.\n')
    manager.verify_install(pid, plan, ACTOR)                    # it was the same and it is not any more
