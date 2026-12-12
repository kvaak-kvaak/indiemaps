import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import areas  # noqa: E402


def test_district_words_are_single_names_with_finnish_genitives():
    els = [{'tags': {'name': 'Kontula', 'name:sv': 'Gårdsbacka'}}, {'tags': {'name': 'Gamla stan'}},
           {'tags': {'name': 'Itäkeskus'}}, {'tags': {'name': 'Ab'}}, {'tags': {'name': 'Sörnäinen'}}]
    fi = areas.district_words(els, 'FI')
    assert {'kontula', 'kontulan', 'gardsbacka', 'itakeskus', 'itakeskuksen', 'sornainen', 'sornaisten'} <= fi
    assert 'gamla stan' not in fi and 'ab' not in fi
    assert areas.district_words(els, 'SE') == {'kontula', 'gardsbacka', 'itakeskus', 'sornainen'}
