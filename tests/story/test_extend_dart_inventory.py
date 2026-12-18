"""Supplemental windows must be distinct from the deployment-based screen."""

from scripts.story.extend_dart_inventory import named_codes, outside


def test_same_file_can_be_extra_for_another_event() -> None:
    assert outside(
        {"46409t2018.txt.gz", "41420t2018.txt.gz", "46409t2019.txt.gz"},
        {"e": "2018", "f": "2018"},
        {("e", "46409t2018.txt.gz")},
    ) == {"46409t2018.txt.gz": ["f"]}


def test_event_page_text_not_attributes_or_postal_codes() -> None:
    assert named_codes('<b id="51407">DARTs 46409, 46410</b> 98115') == {"46409", "46410"}
