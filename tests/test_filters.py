"""Pins what the Jinja filters return today (characterization: if one of these changes, so does a rendered file or an API call)."""
import re

import bazarr
import qbittorrent

# qbt_password_hash("test-password", "homelab"), worked out outside the filter with openssl:
#   SALT=$(printf homelab | sha256sum | cut -c1-32)
#   openssl kdf -keylen 64 -kdfopt digest:SHA512 -kdfopt pass:test-password -kdfopt hexsalt:$SALT \
#     -kdfopt iter:100000 -binary PBKDF2 | base64 -w0
EXPECTED_HASH = ("@ByteArray(i+C1RF/KbrFtFMb06v8c8Q==:"
                 "4K9zczsIsFGzTzhUy7Mqdc1XZHo4mYImz5urk34l+tzsCvh9S/7cChZfPj5LgcTzeBBbnaS0IKWoujRHcZSKMg==)")


def test_qbt_password_hash_known_answer():
    assert qbittorrent.qbt_password_hash("test-password", "homelab") == EXPECTED_HASH


def test_qbt_password_hash_format_and_seed():
    first = qbittorrent.qbt_password_hash("test-password", "homelab")
    assert re.fullmatch(r"@ByteArray\([A-Za-z0-9+/=]{24}:[A-Za-z0-9+/=]{88}\)", first)
    assert qbittorrent.qbt_password_hash("test-password", "homelab") == first
    assert qbittorrent.qbt_password_hash("test-password", "other").split(":")[0] != first.split(":")[0]


def test_bazarr_settings_form_returns_only_what_differs():
    wanted = {"general": {"use_sonarr": True, "port": 6767, "languages": ["nl", "en"]}, "sonarr": {"ip": "sonarr"}}
    current = {"general": {"use_sonarr": False, "port": 6767, "languages": ["nl", "en"]}}
    assert bazarr.bazarr_settings_form(wanted, current) == {
        "settings-general-use_sonarr": "true",   # booleans become strings
        "settings-sonarr-ip": "sonarr",          # a section Bazarr does not have yet
    }


def test_bazarr_settings_form_passes_lists_through_and_is_empty_when_equal():
    assert bazarr.bazarr_settings_form({"general": {"languages": ["nl"]}}, {"general": {"languages": ["en"]}}) == {
        "settings-general-languages": ["nl"]}
    same = {"general": {"port": 6767}}
    assert bazarr.bazarr_settings_form(same, same) == {}


def test_bazarr_language_profile():
    assert bazarr.bazarr_language_profile(["nl", "en"], 7, "Dutch and English") == {
        "profileId": 7, "name": "Dutch and English", "cutoff": None,
        "items": [
            {"id": 1, "language": "nl", "audio_exclude": "False", "audio_only_include": "False", "hi": "False", "forced": "False"},
            {"id": 2, "language": "en", "audio_exclude": "False", "audio_only_include": "False", "hi": "False", "forced": "False"},
        ],
        "mustContain": [], "mustNotContain": [], "originalFormat": None, "tag": None,
    }
