from datetime import date

from scripts.story.screen_pacific_archives import (
    direct_leads,
    index_hits,
    ncei_index_entries,
    pmel_index_entries,
)


def test_index_date_screen_checks_text_and_href_and_preserves_adjacent_dates() -> None:
    html = """
      <p><a href="solomon20140412/">2014 Solomon Islands</a></p>
      <p><a href="entry/">April 13, 2014 earthquake and tsunami</a></p>
      <p><a href="test/">April 15, 2014 later event</a></p>
      <script>document.write("April 13, 2014");</script>
    """
    hits = index_hits(html, "https://example.org/archive/", date(2014, 4, 13))
    assert {(h.day, h.url) for h in hits} == {
        (date(2014, 4, 12), "https://example.org/archive/solomon20140412/"),
        (date(2014, 4, 13), "https://example.org/archive/entry/"),
    }


def test_direct_leads_only_report_material_links_not_images_as_vector_products() -> None:
    html = """
      <a href="map.jpg">Travel-time map</a>
      <a href="contours.nc">Arrival time grid</a>
      <a href="ElSalvador.kmz">Google Earth File</a>
      <a href="photo.jpeg">Team photograph</a>
      <a href="javascript:alert(1)">Travel time</a>
    """
    assert [r.kind for r in direct_leads(html, "https://example.org/")] == [
        "rendered_image_lead",
        "possible_native_file_lead",
        "native_extension_semantics_unverified",
    ]


def test_pmel_preserves_declared_date_separately_from_href_date_token() -> None:
    html = (
        "<script>\n"
        'events[1] = [12.139,-88.590,"August 27, 2012","El Salvador",7.3,'
        r'"<a href=\"elsalvador20120826/\">Page</a>","","icon.png"];'
        '\nevents[2] = [45.0,-125.0,"Simulated","Cascadia",9.0,"","","icon.png"];\n'
        "</script>"
    )
    (entry,) = pmel_index_entries(html, "https://example.org/")
    assert (entry.day, entry.url, entry.basis) == (
        date(2012, 8, 27),
        "https://example.org/elsalvador20120826/",
        "pmel_event_array",
    )


def test_ncei_index_does_not_treat_body_dates_as_event_headings() -> None:
    html = """
      <button data-target="#collapse-12">
        <div class="accordion-icon-text-wrapper">2022 January 15: Tonga Tsunami Event</div>
      </button>
      <p>Compare with January 14, 2022 and September 29, 2009.</p>
    """
    (entry,) = ncei_index_entries(html, "https://example.org/events")
    assert (entry.day, entry.url) == (date(2022, 1, 15), "https://example.org/events#collapse-12")
