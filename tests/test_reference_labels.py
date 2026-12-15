"""Coordinates read from a file land on the markers detected in the photos, whatever the spacing of their names."""
from pyarchinit_photogrammetry.core.document import Document
from pyarchinit_photogrammetry.core.marker import Projection


def _chunk_with_targets(*labels):
    """Coded targets as the detection leaves them: a code and a photo each."""
    ch = Document().add_chunk()
    ch.crs = "EPSG:32632"
    for i, label in enumerate(labels, 1):
        m = ch.add_marker(label)
        m.code, m.projections[0] = i, Projection(10.0 * i, 10.0, False)
    return ch


def test_a_name_written_without_its_space_finds_the_detected_target(tmp_path):
    ch = _chunk_with_targets("target 1", "target 2")
    gcp = tmp_path / "gcp.txt"
    gcp.write_text("+proj=utm +zone=32 +datum=WGS84 +units=m +no_defs\r\n"
                   "target1 560258.283 4923791.903 674.690\r\n"
                   "TARGET_2 560254.234 4923793.668 674.508\r\n")
    assert ch.import_reference(gcp) == 2
    assert [m.label for m in ch.markers] == ["target 1", "target 2"]
    assert ch.markers[0].reference.location == [560258.283, 4923791.903, 674.690]
    assert ch.markers[1].reference.location == [560254.234, 4923793.668, 674.508]


def test_the_exact_name_wins_over_a_looser_one(tmp_path):
    ch = _chunk_with_targets("target 1", "target1")
    gcp = tmp_path / "gcp.csv"
    gcp.write_text("target1,1,2,3\n")
    assert ch.import_reference(gcp) == 1
    assert ch.markers[1].reference.location == [1.0, 2.0, 3.0]
    assert ch.markers[0].reference.location is None


def test_a_name_matching_no_target_is_still_a_new_marker(tmp_path):
    ch = _chunk_with_targets("target 1")
    gcp = tmp_path / "gcp.csv"
    gcp.write_text("base,1,2,3\n")
    assert ch.import_reference(gcp) == 1
    assert [m.label for m in ch.markers] == ["target 1", "base"]


def test_the_crs_line_on_top_of_the_file_is_read_as_the_crs_of_the_file(tmp_path):
    ch = Document().add_chunk()  # local: the file gives the system
    gcp = tmp_path / "gcp.txt"
    gcp.write_text("+proj=utm +zone=32 +datum=WGS84 +units=m +no_defs\n"
                   "target1 560258.283 4923791.903 674.690\n"
                   "target2 560254.234 4923793.668 674.508\n")
    assert ch.import_reference(gcp) == 2
    assert ch.crs == "EPSG:32632"


def test_spaces_and_tabs_between_the_columns_after_a_line_of_another_shape(tmp_path):
    ch = Document().add_chunk()
    gcp = tmp_path / "gcp.txt"
    gcp.write_text("EPSG:32633\nA\t1\t2\t3\nB  4  5  6\n")
    assert ch.import_reference(gcp) == 2
    assert ch.crs == "EPSG:32633"
    assert [m.reference.location for m in ch.markers] == [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]


def test_the_references_on_no_photo_are_named(tmp_path):
    from pyarchinit_photogrammetry.markers.gcp import unseen_references

    ch = _chunk_with_targets("target 1")
    ch.markers[0].reference.location = [1.0, 2.0, 3.0]
    gcp = tmp_path / "gcp.csv"
    gcp.write_text("target1,1,2,3\npoint 9,4,5,6\n")
    ch.import_reference(gcp)
    assert unseen_references(ch) == ["point 9"]


def test_two_points_of_the_file_with_close_names_stay_two(tmp_path):
    ch = Document().add_chunk()
    gcp = tmp_path / "gcp.csv"
    gcp.write_text("P12,1,2,3\nP1-2,4,5,6\nA1,7,8,9\na1,10,11,12\n")
    assert ch.import_reference(gcp, crs="LOCAL") == 4
    assert {m.label: m.reference.location for m in ch.markers} == {
        "P12": [1.0, 2.0, 3.0], "P1-2": [4.0, 5.0, 6.0], "A1": [7.0, 8.0, 9.0], "a1": [10.0, 11.0, 12.0]}


def test_a_close_name_leaves_a_point_imported_before_alone(tmp_path):
    ch = Document().add_chunk()
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    first.write_text("P12,1,2,3\n")
    second.write_text("P1-2,4,5,6\n")
    ch.import_reference(first, crs="LOCAL")
    ch.import_reference(second, crs="LOCAL")
    assert {m.label: m.reference.location for m in ch.markers} == {"P12": [1.0, 2.0, 3.0], "P1-2": [4.0, 5.0, 6.0]}


def test_semicolons_and_decimal_commas_after_a_crs_line(tmp_path):
    ch = Document().add_chunk()
    gcp = tmp_path / "gcp.csv"
    gcp.write_text("EPSG:32632\nP1;560258,28;4923791,90;674,69\nP2;560254,23;4923793,67;674,51\n")
    rows = __import__("pyarchinit_photogrammetry.markers.gcp", fromlist=["x"])._parse_rows(gcp, None, 0)
    assert rows[1] == ["P1", "560258,28", "4923791,90", "674,69"]
    assert ch.import_reference(gcp) == 2
    assert ch.markers[0].reference.location == [560258.28, 4923791.90, 674.69]


def test_the_crs_line_is_found_below_a_comment_and_with_a_name_after_it(tmp_path):
    from pyarchinit_photogrammetry.markers.gcp import _header_crs

    gcp = tmp_path / "gcp.txt"
    gcp.write_text("# survey 2024-06-01\nEPSG:32632 WGS 84 / UTM zone 32N\nP1 1 2 3\n")
    assert _header_crs(gcp, 0) == "EPSG:32632"


def test_only_the_points_of_this_file_are_said_to_be_on_no_photo(tmp_path):
    from pyarchinit_photogrammetry.markers.gcp import unseen_references

    ch = _chunk_with_targets("target 1")
    ch.add_marker("old").reference.location = [0.0, 0.0, 0.0]
    gcp = tmp_path / "gcp.csv"
    gcp.write_text("target1,1,2,3\npoint 9,4,5,6\n")
    imported = []
    ch.import_reference(gcp, imported=imported)
    assert imported == ["target 1", "point 9"]
    assert unseen_references(ch) == ["old", "point 9"]
    assert unseen_references(ch, imported) == ["point 9"]
