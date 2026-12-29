from fpdf import FPDF

from .. import clock


# The built-in fonts only know Latin-1 and raise an error for anything else.
def printable(text):
    return str(text).encode("latin-1", "replace").decode("latin-1")


def build_letter(offer):
    application = offer.application
    student, opening = application.student, application.drive.opening
    pdf = FPDF()
    # Otherwise the text {nb} would be printed as the number of pages.
    pdf.alias_nb_pages(None)
    pdf.set_margin(20)
    pdf.add_page()

    def line(text, style="", size=11, gap=0):
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(0, 7, printable(text), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    def row(label, value):
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(50, 7, label)
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(0, 7, printable(value), align="L", new_x="LMARGIN", new_y="NEXT")

    line(opening.company.name, "B", 16)
    line("Offer of Employment", "B", 13, gap=4)
    row("Reference", offer.code)
    row("Revision", offer.version)
    row("Date", f"{clock.today():%d %b %Y}")
    pdf.ln(4)
    row("Candidate", student.user.name)
    row("Roll number", student.roll_no)
    row("Department", application.department)
    pdf.ln(4)
    line("We are pleased to offer you employment on the following terms.", gap=2)
    row("Designation", offer.designation)
    row("CTC per year", f"INR {offer.ctc:,} ({offer.ctc / 100000:.2f} LPA)")
    row("Joining date", f"{offer.joining_date:%d %b %Y}")
    row("Respond by", f"{offer.expires_on:%d %b %Y}")
    pdf.ln(4)
    line("To accept or decline, log in to the Training and Placement Management System and open My offers. "
         "The offer expires at the end of the respond by date.", gap=4)
    line("The Training and Placement Officer keeps the original of this letter under the reference above.", size=9)
    return bytes(pdf.output())
