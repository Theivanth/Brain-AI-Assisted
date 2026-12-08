"""Optional local DICOM header inventory. No pixels or diagnostic inference."""

from pathlib import Path
from .domain import required_text


def inventory_study(directory, *, expected_patient_id, expected_study_uid):
    """Inspect one linked study and reject mismatches, mixed modalities and duplicates.

    Output can contain patient-associated filenames/UIDs and must remain local.
    Reading headers is not de-identification, series completeness checking, or
    image preprocessing. Enhanced multiframe objects are counted by frames.
    """
    required_text(expected_patient_id, "expected_patient_id")
    required_text(expected_study_uid, "expected_study_uid")
    try:
        import pydicom
    except ImportError as exc:
        raise RuntimeError("Install the optional pydicom dependency to inspect local DICOM headers") from exc
    root = Path(directory)
    if not root.is_dir():
        raise ValueError("DICOM input must be a directory")
    paths = sorted(path for path in root.rglob("*") if path.is_file())
    if not paths:
        raise ValueError("no files in DICOM study directory")
    instances = []
    seen = set()
    modalities = set()
    for path in paths:
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("DICOM inventory does not follow linked files outside the input directory")
        try:
            header = pydicom.dcmread(path, stop_before_pixels=True, force=False)
        except Exception as exc:
            raise ValueError("input contains an unreadable DICOM file") from exc
        if str(getattr(header, "PatientID", "")) != expected_patient_id:
            raise ValueError("DICOM patient identity mismatch")
        if str(getattr(header, "StudyInstanceUID", "")) != expected_study_uid:
            raise ValueError("DICOM study identity mismatch")
        modality = str(getattr(header, "Modality", ""))
        if modality not in ("CT", "MR"):
            raise ValueError("DICOM modality must be CT or MR")
        modalities.add(modality)
        series = required_text(str(getattr(header, "SeriesInstanceUID", "")), "SeriesInstanceUID")
        sop = required_text(str(getattr(header, "SOPInstanceUID", "")), "SOPInstanceUID")
        if sop in seen:
            raise ValueError("duplicate DICOM SOP instance UID")
        seen.add(sop)
        frame_count = int(getattr(header, "NumberOfFrames", 1))
        if frame_count < 1:
            raise ValueError("DICOM NumberOfFrames must be positive")
        instances.append({"path": path.relative_to(root).as_posix(), "series_uid": series,
                          "sop_instance_uid": sop, "frame_count": frame_count})
    if len(modalities) != 1:
        raise ValueError("mixed CT and MR input is not a single supported study")
    return {"schema_version": "1.0", "study_uid": expected_study_uid,
            "patient_link_verified": True, "modality": next(iter(modalities)),
            "instances": instances, "instance_count": len(instances),
            "series_count": len({item["series_uid"] for item in instances}),
            "frame_count": sum(item["frame_count"] for item in instances),
            "pixel_analysis_performed": False, "classification": "hospital_local_only"}
