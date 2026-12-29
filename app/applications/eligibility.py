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
        unmet.append(f"CGPA must be {opening.min_cgpa:.2f} or more. Yours is {student.cgpa if student.cgpa is not None else 'not set'}.")
    if student.backlogs is None or student.backlogs > opening.max_backlogs:
        unmet.append(f"Backlogs must be {opening.max_backlogs} or fewer. Yours is {student.backlogs if student.backlogs is not None else 'not set'}.")
    if student.department not in opening.departments:
        unmet.append(f"Department must be one of: {', '.join(opening.departments)}. Yours is {student.department if student.department is not None else 'not set'}.")
    if student.passing_year != opening.passing_year:
        unmet.append(f"Passing year must be {opening.passing_year}. Yours is {student.passing_year if student.passing_year is not None else 'not set'}.")
    if student.placement_status == "PLACED" and drive.category != "DREAM":
        unmet.append("You are already placed, so you can apply only to DREAM drives.")
    return unmet
