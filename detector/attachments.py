"""Risky attachment checks. Files are never executed or unpacked."""

from detector.models import Attachment, Finding

EXECUTABLES = {
    "exe", "scr", "com", "bat", "cmd", "pif", "msi", "js", "jse", "vbs", "vbe",
    "ps1", "wsf", "hta", "lnk", "jar", "dmg", "pkg",
}
MACRO_FILES = {"docm", "dotm", "xlsm", "xltm", "xlam", "pptm", "potm", "ppsm"}
ARCHIVES = {"zip", "rar", "7z", "iso", "img", "gz"}
DOCUMENTS = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "jpg", "jpeg", "png"}

RIGHT_TO_LEFT_OVERRIDE = "\u202e"  # makes "invoice[RLO]fdp.exe" display as "invoiceexe.pdf"
WINDOWS_PROGRAM_HEADER = b"MZ"


def check_attachments(attachments: list[Attachment]) -> list[Finding]:
    return [finding for attachment in attachments for finding in _check(attachment)]


def _check(attachment: Attachment) -> list[Finding]:
    name = attachment.filename
    # Windows ignores trailing dots and spaces, so "a.exe. " still runs
    extensions = [part.strip().lower() for part in name.rstrip(". ").split(".")[1:]]
    last = extensions[-1] if extensions else ""

    findings = []
    if RIGHT_TO_LEFT_OVERRIDE in name:
        findings.append(Finding("attachment_rtl_override", name))

    if last in EXECUTABLES:
        findings.append(Finding("attachment_executable", name))
        if len(extensions) > 1 and extensions[-2] in DOCUMENTS:
            findings.append(Finding("attachment_double_extension", name))
    elif attachment.content.startswith(WINDOWS_PROGRAM_HEADER):
        findings.append(Finding("attachment_disguised_program", f"{name} is a Windows program"))

    if last in MACRO_FILES:
        findings.append(Finding("attachment_macro", name))
    elif last in ("html", "htm", "svg"):
        findings.append(Finding("attachment_html", name))
    elif last in ARCHIVES:
        findings.append(Finding("attachment_archive", name))
    return findings
