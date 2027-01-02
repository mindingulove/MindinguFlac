from types import SimpleNamespace

import release_updates
from release_updates import check_release, valid_release_url


def response(tag='v1.5.3', **extra):
    data = {'tag_name': tag, 'html_url': 'https://github.com/mindingulove/MindinguFlac/releases/tag/' + tag, **extra}
    return SimpleNamespace(get=lambda *args, **kwargs: SimpleNamespace(raise_for_status=lambda: None, json=lambda: data))


def test_only_newer_stable_release_is_announced(monkeypatch):
    monkeypatch.setattr(release_updates, 'APP_VERSION', '1.5.2')
    assert check_release(response('v1.5.3'))['available']
    assert not check_release(response('v1.5.2'))['available']
    assert not check_release(response('v1.5'))['available']
    assert not check_release(response('v1.4.5'))['available']
    assert not check_release(response('v1.4.3'))['available']
    assert not check_release(response('v1.5.3', prerelease=True))['available']
    assert not check_release(response('v1.5.3', draft=True))['available']
    assert not check_release(response('v1.5.3-beta'))['available']


def test_current_release_is_not_announced_again():
    assert not check_release(response(release_updates.APP_VERSION))['available']


def test_release_link_is_exactly_the_public_project_tag():
    assert valid_release_url('https://github.com/mindingulove/MindinguFlac/releases/tag/v1.4.6')
    assert not valid_release_url('https://github.com/other/MindinguFlac/releases/tag/v1.4.6')
    assert not valid_release_url('https://github.com.evil.test/mindingulove/MindinguFlac/releases/tag/v1.4.6')
    assert not valid_release_url('https://github.com/mindingulove/MindinguFlac/releases/tag/v1.4.6?redirect=evil')
    fake = SimpleNamespace(get=lambda *a, **kw: SimpleNamespace(raise_for_status=lambda: None, json=lambda: {'tag_name':'v1.4.6','html_url':'https://evil.test'}))
    assert not check_release(fake)['available']
