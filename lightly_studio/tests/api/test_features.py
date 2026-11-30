from pytest_mock import MockerFixture

from lightly_studio.api import features


def test_get_active_features(mocker: MockerFixture) -> None:
    mocker.patch.object(features, "LIGHTLY_STUDIO_ANALYTICS_ENABLED", True)
    mocker.patch.object(features, "LIGHTLY_STUDIO_TILE_FIELDS_ENABLED", False)

    assert features._get_active_features() == [
        features.ANALYTICS_FEATURE,
        features.ONBOARDING_FEATURE,
    ]


def test_get_active_features__with_analytics_disabled(mocker: MockerFixture) -> None:
    """Opting out must also stop the GUI from starting PostHog."""
    mocker.patch.object(features, "LIGHTLY_STUDIO_ANALYTICS_ENABLED", False)
    mocker.patch.object(features, "LIGHTLY_STUDIO_TILE_FIELDS_ENABLED", False)

    assert features._get_active_features() == [features.ONBOARDING_FEATURE]


def test_get_active_features__with_tile_fields_enabled(mocker: MockerFixture) -> None:
    mocker.patch.object(features, "LIGHTLY_STUDIO_TILE_FIELDS_ENABLED", True)

    assert features.TILE_FIELDS_FEATURE in features._get_active_features()
