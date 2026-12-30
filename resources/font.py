import rez
from io import BytesIO

# FInf (Font/Style Information) resource, ID 128
# Array of 10-byte records (up to 48 entries, indexed by rich-text opcodes 0xC0..0xEF):
#   u2be font_id  - Classic Mac font ID (0=Chicago, 2=New York, 3=Geneva, 4=Monaco, 20=Times, 21=Helvetica, 22=Courier, 23=Symbol)
#   u2be size     - Point size (e.g., 9, 10, 12, 14, 16, 18)
#   u2be face     - QuickDraw Style bits (low 7 bits) + THINK Reference flags:
#                     0x0001 = Bold
#                     0x0002 = Italic
#                     0x0004 = Underline
#                     0x0008 = Outline
#                     0x0010 = Shadow
#                     0x0020 = Condense
#                     0x0040 = Extend
#                     0x0080 = Hyperlink style
#                     0x0200 = External / cross-database hyperlink style
#   u2be ascent   - Line ascent / height in pixels
#   u2be descent  - Line descent in pixels


class FontMapper:

    MONO_FONT_IDS = {4, 22}  # Monaco, Courier

    def __init__(self, resourceBytes):
        self.__load(resourceBytes)

    def get(self, id):
        if 0 <= id < len(self.__fontInfos):
            return self.__fontInfos[id]
        if self.__fontInfos:
            return self.__fontInfos[0]
        return {'SIZE': 10, 'FONT': 'Arial, sans-serif', 'FONTID': 3, 'IS_MONO': False, 'LINK': False, 'EXTERNAL_LINK': False}

    def isLinkStyle(self, id):
        if 0 <= id < len(self.__fontInfos):
            return self.__fontInfos[id].get('LINK', False)
        return False

    def isMonospaceStyle(self, id):
        if 0 <= id < len(self.__fontInfos):
            return self.__fontInfos[id].get('IS_MONO', False)
        return False

    def fontIDToFamily(self, id):
        sans = 'Geneva, Verdana, Arial, Helvetica, sans-serif'
        serif = 'Georgia, "Times New Roman", Times, serif'
        mono = 'Monaco, Menlo, Consolas, "Courier New", monospace'

        fontIDToNameMap = {
            0: sans,            # Chicago (System Font)
            1: sans,            # Geneva (Application Font)
            2: serif,           # New York
            3: sans,            # Geneva
            4: mono,            # Monaco
            5: serif,           # Venice
            6: serif,           # London
            7: serif,           # Athens
            8: sans,            # San Francisco
            9: serif,           # Toronto
            10: sans,
            11: sans,           # Cairo
            12: sans,           # Los Angeles
            20: serif,          # Times
            21: sans,           # Helvetica
            22: mono,           # Courier
            23: 'Symbol, serif',  # Symbol
            24: sans,           # Mobile
        }

        return fontIDToNameMap.get(id, sans)

    def count(self):
        return len(self.__fontInfos)

    def __load(self, resourceBytes):
        self.__fontInfos = []

        data = rez.getFromByteArray(resourceBytes, 'FInf', 128)
        if not data:
            return

        f = BytesIO(data)
        while f.tell() + 10 <= len(data):
            font_id = int.from_bytes(f.read(2), 'big')
            size = int.from_bytes(f.read(2), 'big')
            face = int.from_bytes(f.read(2), 'big')
            ascent = int.from_bytes(f.read(2), 'big')
            descent = int.from_bytes(f.read(2), 'big')

            style = {
                'FONTID': font_id,
                'SIZE': size,
                'FONT': self.fontIDToFamily(font_id),
                'IS_MONO': font_id in self.MONO_FONT_IDS,
                'FACE': face,
                'ASCENT': ascent,
                'DESCENT': descent,
                'LINK': bool(face & 0x0080),
                'EXTERNAL_LINK': bool(face & 0x0200),
            }

            if face & 0x0001:
                style['BOLD'] = True
            if face & 0x0002:
                style['ITALIC'] = True
            if face & 0x0004:
                style['UNDERLINED'] = True
            if face & 0x0008:
                style['OUTLINED'] = True
            if face & 0x0010:
                style['SHADOWED'] = True
            if face & 0x0020:
                style['CONDENSED'] = True
            if face & 0x0040:
                style['EXTENDED'] = True

            self.__fontInfos.append(style)
