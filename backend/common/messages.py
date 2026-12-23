"""Uzbek texts for DRF's built-in errors. DRF ships no Uzbek locale, and these reach users as they are."""

from rest_framework import exceptions, relations, serializers

_BOUNDS = {
    "max_value": "Qiymat {max_value} dan oshmasligi kerak.",
    "min_value": "Qiymat {min_value} dan kam bo'lmasligi kerak.",
    "max_string_length": "Qiymat juda uzun.",
}

_FIELD_MESSAGES = {
    serializers.Field: {"required": "Bu maydonni to'ldiring.", "null": "Bu maydonni to'ldiring."},
    serializers.BooleanField: {"invalid": "Ha yoki yo'q qiymatini tanlang."},
    serializers.CharField: {
        "invalid": "Matn kiriting.",
        "blank": "Bu maydonni to'ldiring.",
        "max_length": "{max_length} ta belgidan oshmasligi kerak.",
        "min_length": "Kamida {min_length} ta belgi kiriting.",
    },
    serializers.RegexField: {"invalid": "Format noto'g'ri."},
    serializers.IntegerField: {"invalid": "Butun son kiriting."} | _BOUNDS,
    serializers.DecimalField: {
        "invalid": "Son kiriting.",
        "max_digits": "Raqamlar soni {max_digits} tadan oshmasligi kerak.",
        "max_decimal_places": "Kasr qismi {max_decimal_places} xonadan oshmasligi kerak.",
        "max_whole_digits": "Butun qismi {max_whole_digits} xonadan oshmasligi kerak.",
    }
    | _BOUNDS,
    serializers.DateField: {"invalid": "Sana noto'g'ri.", "datetime": "Sana noto'g'ri."},
    serializers.DateTimeField: {
        "invalid": "Sana va vaqt noto'g'ri.",
        "date": "Vaqtni ham kiriting.",
        "make_aware": "Sana va vaqt noto'g'ri.",
        "overflow": "Sana va vaqt noto'g'ri.",
    },
    serializers.TimeField: {"invalid": "Vaqt noto'g'ri."},
    serializers.ChoiceField: {"invalid_choice": "Ro'yxatdagi qiymatlardan birini tanlang."},
    serializers.FileField: {
        "required": "Fayl tanlang.",
        "invalid": "Fayl yuborilmadi.",
        "no_name": "Fayl nomi yo'q.",
        "empty": "Fayl bo'sh.",
        "max_length": "Fayl nomi {max_length} ta belgidan oshmasligi kerak.",
    },
    relations.PrimaryKeyRelatedField: {
        "required": "Bu maydonni to'ldiring.",
        "does_not_exist": "Bunday yozuv topilmadi.",
        "incorrect_type": "Ro'yxatdagi qiymatlardan birini tanlang.",
    },
    serializers.Serializer: {"invalid": "Ma'lumotlar noto'g'ri."},
}

_ERROR_DETAILS = {
    exceptions.APIException: "Serverda xatolik yuz berdi.",
    exceptions.ValidationError: "Ma'lumotlar noto'g'ri.",
    exceptions.ParseError: "So'rov formati noto'g'ri.",
    exceptions.AuthenticationFailed: "Kirish ma'lumotlari noto'g'ri.",
    exceptions.NotAuthenticated: "Avval tizimga kiring.",
    exceptions.PermissionDenied: "Bu amal uchun ruxsatingiz yo'q.",
    exceptions.NotFound: "Ma'lumot topilmadi.",
    exceptions.MethodNotAllowed: "{method} usuliga ruxsat yo'q.",
    exceptions.NotAcceptable: "So'ralgan format qo'llab-quvvatlanmaydi.",
    exceptions.UnsupportedMediaType: "{media_type} turi qo'llab-quvvatlanmaydi.",
}


def install() -> None:
    for field, messages in _FIELD_MESSAGES.items():
        field.default_error_messages = field.default_error_messages | messages
    for error, detail in _ERROR_DETAILS.items():
        error.default_detail = detail
    exceptions.Throttled.default_detail = "So'rovlar juda ko'p."
    exceptions.Throttled.extra_detail_singular = "{wait} soniyadan keyin qayta urining."
    exceptions.Throttled.extra_detail_plural = "{wait} soniyadan keyin qayta urining."
