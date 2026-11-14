"""
Creates the sample contract PDFs used to develop and test document processing (Phase 4)
and, later, RAG and AI analysis (Phases 5–6).

Run from the backend folder:
    .venv/bin/python -m scripts.make_samples

Writes to backend/samples/:
    rental-agreement.pdf            2-page text PDF: repeated header, "Page X of Y" footer, numbered clauses
    nda.pdf                         2-page text PDF
    employment-offer.pdf            2-page text PDF (contains a deliberately risky non-compete clause)
    rental-agreement-scanned.pdf    the rental agreement as page IMAGES only (like a phone/office scan): no text layer
    service-agreement-mixed.pdf     a typed page + a scanned annexure page (a real-world mix)
    ground-truth/<name>.txt         the exact body text of each document, to measure extraction/OCR accuracy (step 4.7)

Every person, company and address here is FICTIONAL. Output is deterministic (fixed dates and random seed),
so re-running the script produces the same files.
"""

import io
import random
from datetime import datetime, timezone
from pathlib import Path

import pypdfium2 as pdfium
from fpdf import FPDF
from PIL import Image, ImageFilter

from app.core.config import BACKEND_DIR

OUT = BACKEND_DIR / "samples"
FIXED_DATE = datetime(2026, 11, 1, tzinfo=timezone.utc)

# ---------- contract texts (title, then sections of (heading, paragraphs)) ----------

RENTAL = {
    "header": "SAMPLE (FICTIONAL) - Residential Rental Agreement - Flat 302, Lakeview Apartments",
    "title": "RESIDENTIAL RENTAL AGREEMENT",
    "intro": [
        "This Rental Agreement is made on 1 March 2026 at Bengaluru between Mr. Ramesh Iyer, residing at "
        "14 Temple Road, Malleswaram, Bengaluru 560003 (the \"Landlord\"), and Ms. Priya Sharma, residing at "
        "88 Park Street, Indiranagar, Bengaluru 560038 (the \"Tenant\").",
        "The Landlord is the owner of Flat No. 302, Lakeview Apartments, 5th Cross, HSR Layout, Bengaluru 560102 "
        "(the \"Premises\"). The Landlord agrees to let and the Tenant agrees to take the Premises on the terms below.",
    ],
    "sections": [
        ("1. TERM", ["The tenancy starts on 1 March 2026 and ends on 31 January 2027, a period of eleven (11) months, "
                     "unless terminated earlier under clause 9."]),
        ("2. RENT", ["The monthly rent is Rs. 27,000 (Rupees Twenty-Seven Thousand only), payable in advance on or before "
                     "the 5th day of each month by bank transfer to the Landlord's account.",
                     "If the rent is paid after the 10th day of the month, the Tenant shall pay a late fee of Rs. 500 for "
                     "each day of delay."]),
        ("3. SECURITY DEPOSIT", ["The Tenant has paid an interest-free security deposit of Rs. 1,50,000 (Rupees One Lakh "
                                 "Fifty Thousand only). The Landlord shall refund the deposit within thirty (30) days after the "
                                 "Tenant hands over the Premises, after deducting unpaid rent, unpaid bills and the cost of "
                                 "repairing damage beyond normal wear and tear."]),
        ("4. MAINTENANCE AND UTILITIES", ["The Tenant shall pay the monthly society maintenance charge of Rs. 3,000 and all "
                                          "electricity, water and gas bills for the tenancy period.",
                                          "Minor repairs costing up to Rs. 2,000 each shall be paid by the Tenant. Major "
                                          "repairs, including structural, plumbing and electrical wiring faults, shall be "
                                          "paid by the Landlord."]),
        ("5. RENT INCREASE", ["If the tenancy is renewed, the rent shall increase by ten percent (10%) over the last rent paid."]),
        ("6. USE OF PREMISES", ["The Premises shall be used only as a residence for the Tenant and her immediate family. "
                                "The Tenant shall not sublet the Premises or run any business from it."]),
        ("7. LOCK-IN PERIOD", ["Neither party may terminate this Agreement during the first six (6) months (the lock-in "
                               "period). If the Tenant leaves during the lock-in period, the rent for the remaining lock-in "
                               "months shall be deducted from the security deposit."]),
        ("8. INSPECTION", ["The Landlord may inspect the Premises at a reasonable time after giving at least twenty-four (24) "
                           "hours' notice to the Tenant."]),
        ("9. TERMINATION AND NOTICE", ["After the lock-in period, either party may terminate this Agreement by giving two (2) "
                                       "months' written notice to the other party.",
                                       "The Landlord may terminate immediately if the rent remains unpaid for more than "
                                       "two (2) consecutive months."]),
        ("10. RENEWAL", ["This Agreement may be renewed for a further eleven (11) months by mutual written consent at least "
                         "thirty (30) days before the end of the term. There is no automatic renewal."]),
        ("11. PAINTING ON EXIT", ["The Tenant shall pay for repainting the Premises when vacating, at a fixed charge of "
                                  "Rs. 15,000, regardless of the condition of the walls."]),
        ("12. GOVERNING LAW AND DISPUTES", ["This Agreement is governed by the laws of India. The courts at Bengaluru shall "
                                            "have exclusive jurisdiction over any dispute arising from it."]),
    ],
    "signatures": ["Landlord: Ramesh Iyer", "Tenant: Priya Sharma", "Witness 1: Anil Kumar", "Witness 2: Meera Nair"],
}

NDA = {
    "header": "SAMPLE (FICTIONAL) - Mutual Non-Disclosure Agreement",
    "title": "MUTUAL NON-DISCLOSURE AGREEMENT",
    "intro": [
        "This Agreement is made on 10 August 2026 between Pixel Works LLP, 22 MG Road, Bengaluru 560001 (\"Pixel Works\"), "
        "and Northwind Analytics Private Limited, 7 Hill View, Pune 411001 (\"Northwind\"), each a \"Party\".",
        "The Parties wish to discuss a possible joint project for a retail analytics dashboard (the \"Purpose\") and may "
        "share confidential information for that Purpose.",
    ],
    "sections": [
        ("1. CONFIDENTIAL INFORMATION", ["\"Confidential Information\" means any business, technical or financial "
                                         "information disclosed by one Party to the other, in any form, that is marked "
                                         "confidential or would reasonably be understood to be confidential."]),
        ("2. OBLIGATIONS", ["The receiving Party shall use the Confidential Information only for the Purpose, shall not "
                            "disclose it to any third party without prior written consent, and shall protect it with at "
                            "least the same care it uses for its own confidential information."]),
        ("3. EXCLUSIONS", ["These obligations do not apply to information that is publicly available, already known to the "
                           "receiving Party, independently developed, or required to be disclosed by law."]),
        ("4. TERM", ["This Agreement starts on the date above and continues for two (2) years. The confidentiality "
                     "obligations survive for three (3) years after this Agreement ends."]),
        ("5. RETURN OF INFORMATION", ["On written request, the receiving Party shall return or destroy all Confidential "
                                      "Information within fifteen (15) days and confirm this in writing."]),
        ("6. REMEDIES", ["A breach may cause irreparable harm, so the disclosing Party may seek an injunction in addition to "
                         "any other remedy. Each Party's total liability under this Agreement is limited to Rs. 10,00,000."]),
        ("7. GOVERNING LAW", ["This Agreement is governed by the laws of India, and the courts at Mumbai shall have "
                              "exclusive jurisdiction."]),
    ],
    "signatures": ["For Pixel Works LLP: Kavya Rao, Partner", "For Northwind Analytics: Daniel D'Souza, Director"],
}

EMPLOYMENT = {
    "header": "SAMPLE (FICTIONAL) - Offer of Employment - Northwind Analytics",
    "title": "OFFER OF EMPLOYMENT",
    "intro": [
        "Date: 2 September 2026",
        "To: Mr. Arjun Menon, 41 Lake View Road, Kochi 682016",
        "Northwind Analytics Private Limited (the \"Company\") is pleased to offer you the position of Data Analyst on "
        "the terms below. This offer is valid until 20 September 2026.",
    ],
    "sections": [
        ("1. START DATE AND PLACE OF WORK", ["Your employment starts on 1 October 2026. Your place of work is the Company's "
                                             "office in Pune, with up to two days of remote work per week."]),
        ("2. COMPENSATION", ["Your annual cost to company is Rs. 12,00,000, paid monthly after tax deductions. You are also "
                             "eligible for an annual performance bonus of up to ten percent (10%) of your fixed salary."]),
        ("3. PROBATION", ["You will be on probation for six (6) months. During probation either party may end the employment "
                          "with fifteen (15) days' notice."]),
        ("4. NOTICE PERIOD", ["After confirmation, either party may end the employment by giving ninety (90) days' written "
                              "notice or salary in lieu of notice."]),
        ("5. WORKING HOURS AND LEAVE", ["Normal working hours are 9:30 am to 6:30 pm, Monday to Friday. You are entitled to "
                                        "twenty-four (24) days of paid leave per calendar year."]),
        ("6. CONFIDENTIALITY AND INTELLECTUAL PROPERTY", ["You shall keep the Company's information confidential during and "
                                                          "after your employment. All work you create in the course of "
                                                          "your employment belongs to the Company."]),
        ("7. NON-COMPETE", ["For twenty-four (24) months after leaving the Company, you shall not work for any company in "
                            "India that offers data analytics services, in any role."]),
        ("8. TRAINING BOND", ["If you leave within eighteen (18) months of joining, you shall repay Rs. 2,00,000 towards "
                              "training costs."]),
        ("9. GOVERNING LAW", ["This offer is governed by the laws of India, and the courts at Pune shall have exclusive "
                              "jurisdiction."]),
    ],
    "signatures": ["For the Company: Sunita Kulkarni, Head of People", "Accepted by: Arjun Menon"],
}

SERVICE = {
    "header": "SAMPLE (FICTIONAL) - Website Maintenance Agreement",
    "title": "WEBSITE MAINTENANCE SERVICES AGREEMENT",
    "intro": [
        "This Agreement is made on 1 November 2026 between Lakeview Bakery, 3 Church Street, Bengaluru 560001 "
        "(the \"Client\"), and Pixel Works LLP, 22 MG Road, Bengaluru 560001 (the \"Provider\").",
    ],
    "sections": [
        ("1. SERVICES", ["The Provider shall maintain the Client's website, including security updates, backups every "
                         "week, and up to ten (10) hours of content changes each month."]),
        ("2. TERM AND RENEWAL", ["This Agreement runs from 1 November 2026 to 31 October 2027 and renews automatically for "
                                 "one (1) year at a time unless either party gives sixty (60) days' written notice before "
                                 "the end of the term."]),
        ("3. FEES", ["The annual fee is Rs. 2,40,000, payable in monthly instalments of Rs. 20,000 as set out in Annexure A. "
                     "Invoices are due within fifteen (15) days."]),
        ("4. SERVICE LEVELS", ["The Provider shall respond to urgent issues within four (4) business hours and fix them "
                               "within one (1) business day."]),
        ("5. LIABILITY", ["The Provider's total liability is limited to the fees paid in the three (3) months before the claim."]),
        ("6. GOVERNING LAW", ["This Agreement is governed by the laws of India, and the courts at Bengaluru shall have "
                              "exclusive jurisdiction."]),
    ],
    "signatures": ["For the Client: Farah Khan, Owner", "For the Provider: Kavya Rao, Partner"],
}

ANNEXURE = [
    "ANNEXURE A - PAYMENT SCHEDULE",
    "Monthly instalment: Rs. 20,000, due on the 1st of each month.",
    "First instalment: 1 November 2026. Last instalment: 1 October 2027.",
    "Late payment: interest at 1.5% per month on overdue amounts.",
    "Bank: State Bank of India, Account name Pixel Works LLP.",
    "Signed and stamped by both parties.",
]


# ---------- writing text PDFs ----------


class ContractPdf(FPDF):
    def __init__(self, header_text: str):
        super().__init__(format="A4")
        self.header_text = header_text
        self.scanned_pages: set[int] = set()  # page numbers that are scans: no typed header/footer on them
        self.set_creation_date(FIXED_DATE)
        self.set_auto_page_break(auto=True, margin=22)
        self.set_margins(22, 22, 22)

    def header(self):  # repeated on every page — step 4.3 must remove it from the text
        if self.page_no() in self.scanned_pages:
            return
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 6, self.header_text, align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

    def footer(self):  # "Page X of Y" — also noise for RAG
        # (fpdf2 writes a page's footer when the NEXT page starts, so a simple on/off flag would hit the wrong page)
        if self.page_no() in self.scanned_pages:
            return
        self.set_y(-15)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}", align="C")

    def add_scanned_page(self, image: Image.Image) -> None:
        """A page that is only a picture (JPEG), filling the whole A4 page — no text layer."""
        jpeg = io.BytesIO()
        image.save(jpeg, "JPEG", quality=70)
        self.scanned_pages.add(self.page_no() + 1)
        self.add_page()
        self.image(jpeg, x=0, y=0, w=self.w, h=self.h)


def write_contract(doc: dict, pdf: ContractPdf | None = None) -> tuple[ContractPdf, list[str]]:
    """Returns the PDF and the body text as written (ground truth, without header/footer)."""
    pdf = pdf or ContractPdf(doc["header"])
    truth = [doc["title"]]
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, doc["title"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "", 11)
    for paragraph in doc["intro"]:
        pdf.multi_cell(0, 6, paragraph, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        truth.append(paragraph)
    for heading, paragraphs in doc["sections"]:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        truth.append(heading)
        for paragraph in paragraphs:
            pdf.multi_cell(0, 6, paragraph, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)
            truth.append(paragraph)
    pdf.ln(8)
    pdf.cell(0, 7, "IN WITNESS WHEREOF the parties have signed this document.", new_x="LMARGIN", new_y="NEXT")
    truth.append("IN WITNESS WHEREOF the parties have signed this document.")
    for line in doc["signatures"]:
        pdf.ln(6)
        pdf.cell(0, 7, f"{line}    Signature: ____________________", new_x="LMARGIN", new_y="NEXT")
        truth.append(f"{line} Signature: ____________________")
    return pdf, truth


# ---------- "scanning" ----------


def scan_pages(pdf: Path | bytes, dpi: int = 200, seed: int = 7) -> list[Image.Image]:
    """Turn each page into a slightly crooked, slightly noisy grayscale image — like a real office scan."""
    rng = random.Random(seed)
    images = []
    document = pdfium.PdfDocument(pdf)
    try:
        for page in document:
            image = page.render(scale=dpi / 72).to_pil().convert("L")
            image = image.rotate(rng.uniform(-0.8, 0.8), resample=Image.Resampling.BICUBIC, expand=False, fillcolor=255)
            image = image.filter(ImageFilter.GaussianBlur(0.4))  # a scanner's soft focus
            pixels = image.load()
            width, height = image.size
            for _ in range(width * height // 400):  # dust specks
                pixels[rng.randrange(width), rng.randrange(height)] = rng.randrange(0, 120)
            images.append(image)
    finally:
        document.close()
    return images


def save_images_as_pdf(images: list[Image.Image], path: Path, dpi: int = 200) -> None:
    """An image-only PDF: there is NO text inside, only pictures of text. pypdf will extract nothing."""
    images[0].save(path, "PDF", save_all=True, append_images=images[1:], resolution=dpi, quality=70,
                   creationDate=FIXED_DATE.timetuple(), modDate=FIXED_DATE.timetuple())  # fixed dates: same bytes on every run


def annexure_image(dpi: int = 200) -> Image.Image:
    pdf = FPDF(format="A4")
    pdf.set_creation_date(FIXED_DATE)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 12, ANNEXURE[0], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for line in ANNEXURE[1:]:
        pdf.cell(0, 9, line, new_x="LMARGIN", new_y="NEXT")
    return scan_pages(bytes(pdf.output()), dpi=dpi, seed=11)[0]  # rendered from memory, no temporary file


def write_truth(name: str, lines: list[str]) -> None:
    (OUT / "ground-truth").mkdir(parents=True, exist_ok=True)
    (OUT / "ground-truth" / f"{name}.txt").write_text("\n".join(lines) + "\n")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    made = []
    for name, doc in [("rental-agreement", RENTAL), ("nda", NDA), ("employment-offer", EMPLOYMENT)]:
        pdf, truth = write_contract(doc)
        pdf.output(str(OUT / f"{name}.pdf"))
        write_truth(name, truth)
        made.append(name)

    # The same rental agreement, but scanned: same words, no text layer.
    save_images_as_pdf(scan_pages(OUT / "rental-agreement.pdf"), OUT / "rental-agreement-scanned.pdf")
    write_truth("rental-agreement-scanned", (OUT / "ground-truth" / "rental-agreement.txt").read_text().splitlines())
    made.append("rental-agreement-scanned")

    # Mixed: typed pages + a scanned, signed annexure appended as the last page.
    # (Built with fpdf2, not by merging with pdfium: pdfium writes a random file ID, so every run would differ.)
    pdf, truth = write_contract(SERVICE)
    pdf.add_scanned_page(annexure_image())
    pdf.output(str(OUT / "service-agreement-mixed.pdf"))
    write_truth("service-agreement-mixed", truth + ANNEXURE)
    made.append("service-agreement-mixed")

    for name in made:
        path = OUT / f"{name}.pdf"
        print(f"{path.relative_to(BACKEND_DIR)}  {path.stat().st_size / 1024:,.0f} KB  {len(pdfium.PdfDocument(path))} pages")


if __name__ == "__main__":
    main()
