/** Searchable language catalog (100+ languages) for the FULATO Translate workspace. */

export type Language = {
  code: string
  name: string
  native: string
  bcp47: string
  rtl?: boolean
}

export const DETECT_LANG: Language = {
  code: 'auto',
  name: 'Detect language',
  native: 'Auto-detect',
  bcp47: 'en-US',
}

export const LANGUAGES: Language[] = [
  { code: 'en', name: 'English', native: 'English', bcp47: 'en-US' },
  { code: 'bn', name: 'Bengali', native: 'বাংলা', bcp47: 'bn-BD' },
  { code: 'ar', name: 'Arabic', native: 'العربية', bcp47: 'ar-SA', rtl: true },
  { code: 'hi', name: 'Hindi', native: 'हिन्दी', bcp47: 'hi-IN' },
  { code: 'ur', name: 'Urdu', native: 'اردو', bcp47: 'ur-PK', rtl: true },
  { code: 'es', name: 'Spanish', native: 'Español', bcp47: 'es-ES' },
  { code: 'fr', name: 'French', native: 'Français', bcp47: 'fr-FR' },
  { code: 'de', name: 'German', native: 'Deutsch', bcp47: 'de-DE' },
  { code: 'zh-CN', name: 'Chinese (Simplified)', native: '简体中文', bcp47: 'zh-CN' },
  { code: 'zh-TW', name: 'Chinese (Traditional)', native: '繁體中文', bcp47: 'zh-TW' },
  { code: 'ja', name: 'Japanese', native: '日本語', bcp47: 'ja-JP' },
  { code: 'ko', name: 'Korean', native: '한국어', bcp47: 'ko-KR' },
  { code: 'pt', name: 'Portuguese', native: 'Português', bcp47: 'pt-PT' },
  { code: 'ru', name: 'Russian', native: 'Русский', bcp47: 'ru-RU' },
  { code: 'it', name: 'Italian', native: 'Italiano', bcp47: 'it-IT' },
  { code: 'tr', name: 'Turkish', native: 'Türkçe', bcp47: 'tr-TR' },
  { code: 'id', name: 'Indonesian', native: 'Bahasa Indonesia', bcp47: 'id-ID' },
  { code: 'ms', name: 'Malay', native: 'Bahasa Melayu', bcp47: 'ms-MY' },
  { code: 'vi', name: 'Vietnamese', native: 'Tiếng Việt', bcp47: 'vi-VN' },
  { code: 'th', name: 'Thai', native: 'ไทย', bcp47: 'th-TH' },
  { code: 'fa', name: 'Persian', native: 'فارسی', bcp47: 'fa-IR', rtl: true },
  { code: 'he', name: 'Hebrew', native: 'עברית', bcp47: 'he-IL', rtl: true },
  { code: 'nl', name: 'Dutch', native: 'Nederlands', bcp47: 'nl-NL' },
  { code: 'pl', name: 'Polish', native: 'Polski', bcp47: 'pl-PL' },
  { code: 'uk', name: 'Ukrainian', native: 'Українська', bcp47: 'uk-UA' },
  { code: 'af', name: 'Afrikaans', native: 'Afrikaans', bcp47: 'af-ZA' },
  { code: 'sq', name: 'Albanian', native: 'Shqip', bcp47: 'sq-AL' },
  { code: 'am', name: 'Amharic', native: 'አማርኛ', bcp47: 'am-ET' },
  { code: 'hy', name: 'Armenian', native: 'Հայերեն', bcp47: 'hy-AM' },
  { code: 'as', name: 'Assamese', native: 'অসমীয়া', bcp47: 'as-IN' },
  { code: 'az', name: 'Azerbaijani', native: 'Azərbaycan dili', bcp47: 'az-AZ' },
  { code: 'eu', name: 'Basque', native: 'Euskara', bcp47: 'eu-ES' },
  { code: 'be', name: 'Belarusian', native: 'Беларуская', bcp47: 'be-BY' },
  { code: 'bs', name: 'Bosnian', native: 'Bosanski', bcp47: 'bs-BA' },
  { code: 'bg', name: 'Bulgarian', native: 'Български', bcp47: 'bg-BG' },
  { code: 'my', name: 'Burmese', native: 'မြန်မာဘာသာ', bcp47: 'my-MM' },
  { code: 'ca', name: 'Catalan', native: 'Català', bcp47: 'ca-ES' },
  { code: 'ceb', name: 'Cebuano', native: 'Sinugbuanong Binisaya', bcp47: 'ceb-PH' },
  { code: 'ny', name: 'Chichewa', native: 'ChiCheŵa', bcp47: 'ny-MW' },
  { code: 'co', name: 'Corsican', native: 'Corsu', bcp47: 'co-FR' },
  { code: 'hr', name: 'Croatian', native: 'Hrvatski', bcp47: 'hr-HR' },
  { code: 'cs', name: 'Czech', native: 'Čeština', bcp47: 'cs-CZ' },
  { code: 'da', name: 'Danish', native: 'Dansk', bcp47: 'da-DK' },
  { code: 'dv', name: 'Dhivehi', native: 'ދިވެހި', bcp47: 'dv-MV', rtl: true },
  { code: 'eo', name: 'Esperanto', native: 'Esperanto', bcp47: 'eo' },
  { code: 'et', name: 'Estonian', native: 'Eesti', bcp47: 'et-EE' },
  { code: 'tl', name: 'Filipino', native: 'Filipino', bcp47: 'fil-PH' },
  { code: 'fi', name: 'Finnish', native: 'Suomi', bcp47: 'fi-FI' },
  { code: 'fy', name: 'Frisian', native: 'Frysk', bcp47: 'fy-NL' },
  { code: 'gl', name: 'Galician', native: 'Galego', bcp47: 'gl-ES' },
  { code: 'ka', name: 'Georgian', native: 'ქართული', bcp47: 'ka-GE' },
  { code: 'el', name: 'Greek', native: 'Ελληνικά', bcp47: 'el-GR' },
  { code: 'gn', name: 'Guarani', native: "Avañe'ẽ", bcp47: 'gn-PY' },
  { code: 'gu', name: 'Gujarati', native: 'ગુજરાતી', bcp47: 'gu-IN' },
  { code: 'ht', name: 'Haitian Creole', native: 'Kreyòl ayisyen', bcp47: 'ht-HT' },
  { code: 'ha', name: 'Hausa', native: 'Hausa', bcp47: 'ha-NG' },
  { code: 'haw', name: 'Hawaiian', native: 'ʻŌlelo Hawaiʻi', bcp47: 'haw-US' },
  { code: 'hmn', name: 'Hmong', native: 'Hmoob', bcp47: 'hmn' },
  { code: 'hu', name: 'Hungarian', native: 'Magyar', bcp47: 'hu-HU' },
  { code: 'is', name: 'Icelandic', native: 'Íslenska', bcp47: 'is-IS' },
  { code: 'ig', name: 'Igbo', native: 'Igbo', bcp47: 'ig-NG' },
  { code: 'ga', name: 'Irish', native: 'Gaeilge', bcp47: 'ga-IE' },
  { code: 'jv', name: 'Javanese', native: 'Basa Jawa', bcp47: 'jv-ID' },
  { code: 'kn', name: 'Kannada', native: 'ಕನ್ನಡ', bcp47: 'kn-IN' },
  { code: 'kk', name: 'Kazakh', native: 'Қазақ тілі', bcp47: 'kk-KZ' },
  { code: 'km', name: 'Khmer', native: 'ខ្មែរ', bcp47: 'km-KH' },
  { code: 'rw', name: 'Kinyarwanda', native: 'Ikinyarwanda', bcp47: 'rw-RW' },
  { code: 'ku', name: 'Kurdish', native: 'Kurdî', bcp47: 'ku-TR', rtl: true },
  { code: 'ky', name: 'Kyrgyz', native: 'Кыргызча', bcp47: 'ky-KG' },
  { code: 'lo', name: 'Lao', native: 'ລາວ', bcp47: 'lo-LA' },
  { code: 'la', name: 'Latin', native: 'Latina', bcp47: 'la' },
  { code: 'lv', name: 'Latvian', native: 'Latviešu', bcp47: 'lv-LV' },
  { code: 'ln', name: 'Lingala', native: 'Lingála', bcp47: 'ln-CD' },
  { code: 'lt', name: 'Lithuanian', native: 'Lietuvių', bcp47: 'lt-LT' },
  { code: 'lb', name: 'Luxembourgish', native: 'Lëtzebuergesch', bcp47: 'lb-LU' },
  { code: 'mk', name: 'Macedonian', native: 'Македонски', bcp47: 'mk-MK' },
  { code: 'mg', name: 'Malagasy', native: 'Malagasy', bcp47: 'mg-MG' },
  { code: 'ml', name: 'Malayalam', native: 'മലയാളം', bcp47: 'ml-IN' },
  { code: 'mt', name: 'Maltese', native: 'Malti', bcp47: 'mt-MT' },
  { code: 'mi', name: 'Maori', native: 'Te Reo Māori', bcp47: 'mi-NZ' },
  { code: 'mr', name: 'Marathi', native: 'मराठी', bcp47: 'mr-IN' },
  { code: 'mn', name: 'Mongolian', native: 'Монгол', bcp47: 'mn-MN' },
  { code: 'ne', name: 'Nepali', native: 'नेपाली', bcp47: 'ne-NP' },
  { code: 'no', name: 'Norwegian', native: 'Norsk', bcp47: 'nb-NO' },
  { code: 'or', name: 'Odia', native: 'ଓଡ଼ିଆ', bcp47: 'or-IN' },
  { code: 'om', name: 'Oromo', native: 'Afaan Oromoo', bcp47: 'om-ET' },
  { code: 'ps', name: 'Pashto', native: 'پښتو', bcp47: 'ps-AF', rtl: true },
  { code: 'pa', name: 'Punjabi', native: 'ਪੰਜਾਬੀ', bcp47: 'pa-IN' },
  { code: 'qu', name: 'Quechua', native: 'Runasimi', bcp47: 'qu-PE' },
  { code: 'ro', name: 'Romanian', native: 'Română', bcp47: 'ro-RO' },
  { code: 'sm', name: 'Samoan', native: 'Gagana Samoa', bcp47: 'sm-WS' },
  { code: 'sa', name: 'Sanskrit', native: 'संस्कृतम्', bcp47: 'sa-IN' },
  { code: 'gd', name: 'Scots Gaelic', native: 'Gàidhlig', bcp47: 'gd-GB' },
  { code: 'sr', name: 'Serbian', native: 'Српски', bcp47: 'sr-RS' },
  { code: 'st', name: 'Sesotho', native: 'Sesotho', bcp47: 'st-ZA' },
  { code: 'sn', name: 'Shona', native: 'ChiShona', bcp47: 'sn-ZW' },
  { code: 'sd', name: 'Sindhi', native: 'سنڌي', bcp47: 'sd-PK', rtl: true },
  { code: 'si', name: 'Sinhala', native: 'සිංහල', bcp47: 'si-LK' },
  { code: 'sk', name: 'Slovak', native: 'Slovenčina', bcp47: 'sk-SK' },
  { code: 'sl', name: 'Slovenian', native: 'Slovenščina', bcp47: 'sl-SI' },
  { code: 'so', name: 'Somali', native: 'Soomaali', bcp47: 'so-SO' },
  { code: 'su', name: 'Sundanese', native: 'Basa Sunda', bcp47: 'su-ID' },
  { code: 'sw', name: 'Swahili', native: 'Kiswahili', bcp47: 'sw-KE' },
  { code: 'sv', name: 'Swedish', native: 'Svenska', bcp47: 'sv-SE' },
  { code: 'tg', name: 'Tajik', native: 'Тоҷикӣ', bcp47: 'tg-TJ' },
  { code: 'ta', name: 'Tamil', native: 'தமிழ்', bcp47: 'ta-IN' },
  { code: 'tt', name: 'Tatar', native: 'Татарча', bcp47: 'tt-RU' },
  { code: 'te', name: 'Telugu', native: 'తెలుగు', bcp47: 'te-IN' },
  { code: 'ti', name: 'Tigrinya', native: 'ትግርኛ', bcp47: 'ti-ET' },
  { code: 'ts', name: 'Tsonga', native: 'Xitsonga', bcp47: 'ts-ZA' },
  { code: 'tk', name: 'Turkmen', native: 'Türkmençe', bcp47: 'tk-TM' },
  { code: 'ak', name: 'Twi', native: 'Twi', bcp47: 'ak-GH' },
  { code: 'ug', name: 'Uyghur', native: 'ئۇيغۇرچە', bcp47: 'ug-CN', rtl: true },
  { code: 'uz', name: 'Uzbek', native: 'Oʻzbekcha', bcp47: 'uz-UZ' },
  { code: 'cy', name: 'Welsh', native: 'Cymraeg', bcp47: 'cy-GB' },
  { code: 'xh', name: 'Xhosa', native: 'isiXhosa', bcp47: 'xh-ZA' },
  { code: 'yi', name: 'Yiddish', native: 'ייִדיש', bcp47: 'yi', rtl: true },
  { code: 'yo', name: 'Yoruba', native: 'Yorùbá', bcp47: 'yo-NG' },
  { code: 'zu', name: 'Zulu', native: 'isiZulu', bcp47: 'zu-ZA' },
]

const BY_CODE = new Map<string, Language>([
  [DETECT_LANG.code, DETECT_LANG],
  ...LANGUAGES.map((l) => [l.code.toLowerCase(), l] as const),
])

export function langByCode(code?: string | null): Language | undefined {
  if (!code) return undefined
  return BY_CODE.get(code.toLowerCase()) || LANGUAGES.find((l) => l.code.toLowerCase() === code.toLowerCase().split('-')[0])
}

export function searchLanguages(query: string, allowAuto: boolean): Language[] {
  const q = query.trim().toLowerCase()
  const base = allowAuto ? [DETECT_LANG, ...LANGUAGES] : LANGUAGES
  if (!q) return base
  return base.filter(
    (l) =>
      l.name.toLowerCase().includes(q) ||
      l.native.toLowerCase().includes(q) ||
      l.code.toLowerCase().includes(q),
  )
}
