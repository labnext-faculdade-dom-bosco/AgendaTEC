import re

from gvdasa.schemas import MOBILE_CONTACT_TYPE, Contact


def phone_normalizer(phone_number: str) -> str:
    digits = re.sub(r'\D', '', phone_number)
    result = re.sub(r'^(?:55)?(\d{2})9?(\d{4})(\d{4})$', r'55\1\2\3', digits)
    return result if len(result) == 12 else ""


def extract_phone_number(contacts: list[Contact]) -> str:
    """Celular do aluno, normalizado; "" se não houver."""
    for contact in contacts:
        if contact.type == MOBILE_CONTACT_TYPE:
            return phone_normalizer(contact.value)
    return ""
