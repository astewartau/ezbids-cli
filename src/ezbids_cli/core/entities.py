"""Entity label extraction for ezBIDS CLI.

This module extracts BIDS entity labels (task, acq, run, dir, echo, etc.)
from acquisition metadata.
"""

import re
from typing import Optional

from ezbids_cli.core.models import Acquisition
from ezbids_cli.schema import (
    get_entity_order,
    get_required_entities,
    validate_entities_for_file,
)


def extract_task_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract task entity from acquisition metadata.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract task from

    Returns
    -------
    str or None
        Task name or None if not found
    """
    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()

    # Common task patterns
    task_patterns = [
        r"task[_-]?(\w+)",
        r"(\w+)[_-]?task",
        r"rest",
        r"motor",
        r"language",
        r"memory",
        r"attention",
        r"emotion",
        r"faces",
        r"localizer",
    ]

    for pattern in task_patterns:
        match = re.search(pattern, desc) or re.search(pattern, proto)
        if match:
            task = match.group(1) if match.lastindex else match.group(0)
            # Clean task name (alphanumeric only)
            task = re.sub(r"[^a-zA-Z0-9]", "", task)
            if task and len(task) >= 2:
                return task

    # Default to "rest" for resting state
    if "rest" in desc or "rest" in proto or "rsfmri" in desc:
        return "rest"

    # For func data without clear task, use generic name
    if acq.datatype == "func":
        return "task"

    return None


def extract_direction_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract phase encoding direction entity.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract direction from

    Returns
    -------
    str or None
        Direction label (AP, PA, LR, RL, etc.) or None
    """
    # Use pre-computed direction if available
    if acq.direction:
        return acq.direction

    # Try to extract from description
    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()

    direction_patterns = [
        (r"[_-](ap)[_-]?", "AP"),
        (r"[_-](pa)[_-]?", "PA"),
        (r"[_-](lr)[_-]?", "LR"),
        (r"[_-](rl)[_-]?", "RL"),
        (r"[_-](si)[_-]?", "SI"),
        (r"[_-](is)[_-]?", "IS"),
    ]

    for pattern, direction in direction_patterns:
        if re.search(pattern, desc) or re.search(pattern, proto):
            return direction

    return None


def extract_acquisition_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract acquisition label entity.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract acq label from

    Returns
    -------
    str or None
        Acquisition label or None
    """
    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()

    # Common acquisition label patterns
    acq_patterns = [
        r"acq[_-]?(\w+)",
        r"(highres|lowres|hires|lores)",
        r"(mb\d+)",  # Multiband
        r"(norm|prenorm|postnorm)",
    ]

    for pattern in acq_patterns:
        match = re.search(pattern, desc) or re.search(pattern, proto)
        if match:
            label = match.group(1) if match.lastindex else match.group(0)
            label = re.sub(r"[^a-zA-Z0-9]", "", label)
            if label:
                return label

    return None


def extract_run_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract run number entity.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract run from

    Returns
    -------
    str or None
        Run number or None
    """
    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()
    path = str(acq.nifti_path).lower()

    # Run patterns - be specific to avoid matching other numbers like TI, TE, etc.
    run_patterns = [
        r"run[_-]?(\d+)",
        r"_r(\d+)_",
    ]

    for pattern in run_patterns:
        for text in [desc, proto, path]:
            match = re.search(pattern, text)
            if match:
                run_num = match.group(1)
                # Pad to 2 digits
                return run_num.zfill(2)

    return None


def extract_echo_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract echo number entity.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract echo from

    Returns
    -------
    str or None
        Echo number or None
    """
    # Use echo number from metadata
    if acq.echo_number is not None:
        return str(acq.echo_number)

    # Try to extract from description or path
    desc = acq.series_description.lower()
    path = str(acq.json_path).lower()

    echo_patterns = [
        r"echo[_-]?(\d+)",
        r"e(\d+)[_-]",
        r"_e(\d+)",
    ]

    for pattern in echo_patterns:
        for text in [desc, path]:
            match = re.search(pattern, text)
            if match:
                return match.group(1)

    return None


def extract_part_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract part entity (mag, phase, real, imag).

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract part from

    Returns
    -------
    str or None
        Part label or None
    """
    desc = acq.series_description.lower()
    path = str(acq.json_path).lower()
    image_type = [x.lower() for x in acq.image_type]

    # Check ImageType
    if "p" in image_type or "phase" in image_type:
        return "phase"
    if "m" in image_type or "magnitude" in image_type:
        return "mag"
    if "real" in image_type:
        return "real"
    if "imaginary" in image_type:
        return "imag"

    # Check description/path
    if "_ph" in path or "phase" in desc:
        return "phase"
    if "mag" in desc and "phase" not in desc:
        return "mag"

    return None


def extract_coil_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract coil entity for multi-coil (uncombined) data.

    Only returns a coil number if dcm2niix identified this as uncombined data
    by adding a _cXX suffix to the filename.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract coil from

    Returns
    -------
    str or None
        Coil number (zero-padded) or None if combined/single-coil
    """
    # dcm2niix adds _cXX suffix when it detects uncombined coil data
    # e.g., _cH1, _cH31, _cC3 for individual coil elements
    # If there's no _c suffix, dcm2niix considers it combined data
    path = str(acq.json_path)

    # Look for dcm2niix coil suffix pattern: _c followed by coil name
    # Examples: _cH1, _cH31, _cC3, _cL01
    match = re.search(r"_c([A-Za-z]+)(\d+)", path)
    if match:
        coil_num = match.group(2)
        return coil_num.zfill(2)

    return None


def is_uncombined_coil_data(acq: Acquisition) -> bool:
    """
    Check if acquisition is uncombined (per-coil) data.

    Relies on dcm2niix's detection - if it added a _cXX suffix,
    it's uncombined data.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to check

    Returns
    -------
    bool
        True if this is uncombined per-coil data
    """
    return extract_coil_entity(acq) is not None


def extract_reconstruction_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract reconstruction entity.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract reconstruction from

    Returns
    -------
    str or None
        Reconstruction label or None
    """
    # Check ImageType for NORM (Siemens intensity normalization)
    # This is scanner-applied post-processing, common with T1w/FLAIR
    image_type = [x.upper() for x in acq.image_type]
    if "NORM" in image_type:
        return "norm"

    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()

    # Check sidecar for ReconstructionMethod (common in PET)
    rec_method = acq.sidecar.get("ReconstructionMethod", "")
    if rec_method:
        label = re.sub(r"[^a-zA-Z0-9]", "", rec_method)
        if label:
            return label

    rec_patterns = [
        r"rec[_-]?(\w+)",
        r"(moco|nomoco)",
        r"(nd|filtered)",
        r"(suvbw|suvlbm|suvbsa|suvr)",  # PET-specific SUV normalizations
        r"(cbf|cbv)",  # Perfusion-specific
    ]

    for pattern in rec_patterns:
        match = re.search(pattern, desc) or re.search(pattern, proto)
        if match:
            label = match.group(1) if match.lastindex else match.group(0)
            label = re.sub(r"[^a-zA-Z0-9]", "", label)
            if label:
                return label

    return None


def extract_tracer_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract tracer entity for PET data.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract tracer from

    Returns
    -------
    str or None
        Tracer label or None
    """
    # Only relevant for PET data
    if acq.datatype != "pet":
        return None

    # Check sidecar for TracerName or Radiopharmaceutical
    tracer_name = acq.sidecar.get("TracerName", "")
    if tracer_name:
        # Clean to alphanumeric BIDS label format
        label = re.sub(r"[^a-zA-Z0-9]", "", tracer_name)
        if label:
            return label

    radiopharm = acq.sidecar.get("Radiopharmaceutical", "")
    if radiopharm:
        label = re.sub(r"[^a-zA-Z0-9]", "", radiopharm)
        if label:
            return label

    # Try to extract from series description
    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()

    # Common PET tracer patterns
    tracer_patterns = [
        r"(18f[_-]?fdg|fdg)",
        r"(11c[_-]?\w+)",
        r"(15o[_-]?\w+)",
        r"(13n[_-]?\w+)",
        r"trc[_-]?(\w+)",
    ]

    for pattern in tracer_patterns:
        match = re.search(pattern, desc) or re.search(pattern, proto)
        if match:
            label = match.group(1) if match.lastindex else match.group(0)
            label = re.sub(r"[^a-zA-Z0-9]", "", label)
            if label:
                return label

    return None


def extract_processing_entity(acq: Acquisition) -> Optional[str]:
    """
    Extract processing entity (proc-) for MEG data.

    Parameters
    ----------
    acq : Acquisition
        Acquisition to extract processing from

    Returns
    -------
    str or None
        Processing label or None
    """
    # Primarily for MEG data
    if acq.datatype != "meg":
        return None

    desc = acq.series_description.lower()
    proto = acq.protocol_name.lower()

    proc_patterns = [
        r"proc[_-]?(\w+)",
        r"(sss|tsss|maxfilter)",  # MEG-specific processing
        r"(raw|filtered|clean)",
    ]

    for pattern in proc_patterns:
        match = re.search(pattern, desc) or re.search(pattern, proto)
        if match:
            label = match.group(1) if match.lastindex else match.group(0)
            label = re.sub(r"[^a-zA-Z0-9]", "", label)
            if label:
                return label

    return None


def _check_megre_has_both_parts(
    acquisitions: list[Acquisition], echo_num: Optional[str]
) -> bool:
    """
    Check if MEGRE acquisitions have both magnitude and phase for a given echo.

    The part entity (part-mag, part-phase) should only be added when BOTH
    magnitude AND phase data exist for the same echo number.

    Parameters
    ----------
    acquisitions : list[Acquisition]
        List of all acquisitions
    echo_num : str or None
        Echo number to check

    Returns
    -------
    bool
        True if both mag and phase exist for this echo
    """
    has_mag = False
    has_phase = False

    for acq in acquisitions:
        if acq.exclude or acq.suffix != "MEGRE":
            continue

        # Check if this acquisition matches the echo number
        acq_echo = extract_echo_entity(acq)
        if acq_echo != echo_num:
            continue

        # Check what part this acquisition is
        part = extract_part_entity(acq)
        if part == "mag":
            has_mag = True
        elif part == "phase":
            has_phase = True

    return has_mag and has_phase


def extract_entity_labels(acquisitions: list[Acquisition]) -> list[Acquisition]:
    """
    Extract entity labels for all acquisitions.

    Parameters
    ----------
    acquisitions : list[Acquisition]
        List of acquisitions

    Returns
    -------
    list[Acquisition]
        Updated acquisitions with entities extracted
    """
    for acq in acquisitions:
        if acq.exclude:
            continue

        entities: dict[str, str] = {}

        # Get required entities from schema
        required = get_required_entities(acq.datatype, acq.suffix)

        # Task entity (required for func)
        if "task" in required or acq.datatype == "func":
            task = extract_task_entity(acq)
            if task:
                entities["task"] = task

        # Direction entity (required for fmap/epi)
        if "direction" in required or acq.datatype == "fmap":
            direction = extract_direction_entity(acq)
            if direction:
                entities["direction"] = direction

        # Echo entity (required for multi-echo)
        if "echo" in required:
            echo = extract_echo_entity(acq)
            if echo:
                entities["echo"] = echo

        # Optional entities - always try to extract
        acq_label = extract_acquisition_entity(acq)
        if acq_label:
            entities["acquisition"] = acq_label

        run = extract_run_entity(acq)
        if run:
            entities["run"] = run

        # Echo if not already extracted
        if "echo" not in entities:
            echo = extract_echo_entity(acq)
            if echo:
                entities["echo"] = echo

        # Part entity - only add when necessary to distinguish mag from phase
        # For fieldmaps (magnitude1/2, phase1/2), part is NOT used - the suffix itself indicates mag/phase
        # For MEGRE/T2starw, part is used when both mag and phase exist
        fmap_suffixes = {"magnitude1", "magnitude2", "phase1", "phase2", "phasediff", "fieldmap"}
        if acq.suffix in fmap_suffixes:
            # Fieldmap suffixes already indicate mag/phase, don't add part entity
            pass
        elif acq.suffix == "MEGRE":
            echo_num = entities.get("echo") or extract_echo_entity(acq)
            if _check_megre_has_both_parts(acquisitions, echo_num):
                part = extract_part_entity(acq)
                if part:
                    entities["part"] = part
        else:
            # For other datatypes, only add part-phase (phase always needs marking)
            # Magnitude is typically the default and doesn't need explicit marking
            part = extract_part_entity(acq)
            if part == "phase":
                entities["part"] = part

        # Coil entity for multi-coil (uncombined) data
        coil = extract_coil_entity(acq)
        if coil:
            entities["coil"] = coil
            # If we have a coil entity, also add rec-uncombined to differentiate
            # from scanner-combined data (unless rec is already set)
            if "reconstruction" not in entities:
                entities["reconstruction"] = "uncombined"

        # Reconstruction entity (if not already set by coil logic)
        if "reconstruction" not in entities:
            rec = extract_reconstruction_entity(acq)
            if rec:
                entities["reconstruction"] = rec

        # PET-specific: tracer entity
        if acq.datatype == "pet":
            tracer = extract_tracer_entity(acq)
            if tracer:
                entities["tracer"] = tracer

        # MEG-specific: task is required, processing is optional
        if acq.datatype == "meg":
            if "task" not in entities:
                task = extract_task_entity(acq)
                if task:
                    entities["task"] = task
            proc = extract_processing_entity(acq)
            if proc:
                entities["processing"] = proc

        acq.entities = entities

        # Validate entities against schema
        if acq.datatype and acq.suffix:
            errors = validate_entities_for_file(acq.datatype, acq.suffix, entities)
            if errors:
                # Filter to only show missing required entities as errors
                missing_required = [e for e in errors if "Missing required" in e]
                if missing_required:
                    acq.error = "; ".join(missing_required)

    return acquisitions


def order_entities(entities: dict[str, str]) -> dict[str, str]:
    """
    Order entities according to BIDS specification.

    Parameters
    ----------
    entities : dict[str, str]
        Unordered entities

    Returns
    -------
    dict[str, str]
        Ordered entities
    """
    entity_order = get_entity_order()
    ordered = {}

    for entity_name in entity_order:
        if entity_name in entities:
            ordered[entity_name] = entities[entity_name]

    # Add any remaining entities not in the standard order
    for key, value in entities.items():
        if key not in ordered:
            ordered[key] = value

    return ordered
