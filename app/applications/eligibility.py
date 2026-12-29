def shown(value):
    return "not set" if value is None else value


# A placed student may still take part in DREAM drives. Used for applications and for offers.
def blocked_by_placement(student, drive):
    return student.placement_status == "PLACED" and drive.category != "DREAM"


# UC-03 step 2: decides whether a student may apply to a drive.
# Returns the unmet criteria in plain words. An empty list means the student is eligible.
def unmet_criteria(student, drive):
    opening = drive.opening
    unmet = []
    if not drive.is_open:
        unmet.append("The drive is closed for applications.")
    if student.status != "VERIFIED":
        unmet.append("Your profile is not verified by the TPO.")
    if student.cgpa is None or student.cgpa < opening.min_cgpa:
        unmet.append(f"CGPA must be {opening.min_cgpa:.2f} or more. Yours is {shown(student.cgpa)}.")
    if student.backlogs is None or student.backlogs > opening.max_backlogs:
        unmet.append(f"Backlogs must be {opening.max_backlogs} or fewer. Yours is {shown(student.backlogs)}.")
    if student.department not in opening.departments:
        unmet.append(f"Department must be one of: {', '.join(opening.departments)}. Yours is {shown(student.department)}.")
    if student.passing_year != opening.passing_year:
        unmet.append(f"Passing year must be {opening.passing_year}. Yours is {shown(student.passing_year)}.")
    if blocked_by_placement(student, drive):
        unmet.append("You are already placed, so you can apply only to DREAM drives.")
    return unmet
