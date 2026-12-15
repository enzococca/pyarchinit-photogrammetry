"""Coordinates read from a file land on the markers detected in the photos, whatever the spacing of their names."""
from pyarchinit_photogrammetry.core.document import Document


def _chunk_with_targets(*labels):
    ch = Document().add_chunk()
    ch.crs = "EPSG:32632"
    for i, label in enumerate(labels, 1):
        ch.add_marker(label).code = i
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
    assert unseen_references(ch) == ["target 1", "point 9"]  # target 1 has no projection yet either
