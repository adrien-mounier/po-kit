"""A moment in the PO's time zone, on Windows and on a Mac, with nothing downloaded. Standard
library only.

    po_time('Romance Standard Time', moment)    # or 'Europe/Paris'; with no moment, now

The zone is named as Windows names it, by the usual name the table below gives each Windows zone, or
by one of that zone's other names below ("Asia/Kolkata" as well as "Asia/Calcutta"), in any case. On
Windows, Windows converts the moment with the rules it keeps for the zone, yearly rules included, and
knows every zone of the machine. On a Mac, the Mac's own zone data converts it, for a zone of the
table, with the rules of the zone's usual name. An empty zone keeps the offset of the moment, or of
the machine's clock. A zone the kit does not know raises ValueError with the sentence the register
tool stops on.

    machine_zone()    # 'Europe/Paris'

The zone this machine is set to, by a name po_time takes on both systems; empty when it has none.
"""
from datetime import datetime, timedelta, timezone
from functools import cache
import os
import sys

UNKNOWN = ("Unknown workspace timezone '{}'. Name it in settings.json by its usual name, as Europe/Paris, "
           "or by its Windows name, as Romance Standard Time.")


def po_time(zone, moment=None):
    """The moment, or now, in the zone: the same instant, with the zone's wall clock and offset."""
    if moment is None:
        moment = datetime.now().astimezone()
    if not zone.strip():
        return moment
    offset = windows_offset(zone, moment) if sys.platform == 'win32' else zoneinfo_offset(zone, moment)
    return moment.astimezone(timezone(offset))


def zoneinfo_offset(zone, moment):
    from zoneinfo import ZoneInfo
    if zone.casefold() not in USUAL_NAME:
        raise ValueError(UNKNOWN.format(zone))
    return moment.astimezone(ZoneInfo(USUAL_NAME[zone.casefold()])).utcoffset()


def machine_zone():
    """The zone the machine is set to, by a name both systems know, or '' when it cannot be told."""
    if sys.platform == 'win32':
        found = DYNAMIC_TIME_ZONE_INFORMATION()
        ctypes.windll.kernel32.GetDynamicTimeZoneInformation(ctypes.byref(found))
        # A clock told not to follow summer time is in no zone the kit can name.
        return '' if found.dynamic_daylight_time_disabled else USUAL_NAME.get(found.key_name.casefold(), '')
    try:
        zone = os.readlink('/etc/localtime').rpartition('zoneinfo/')[2]
    except OSError:
        return ''
    return zone if zone.casefold() in USUAL_NAME else ''


if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes

    class SYSTEMTIME(ctypes.Structure):
        _fields_ = [(name, wintypes.WORD) for name in
                    ('year', 'month', 'weekday', 'day', 'hour', 'minute', 'second', 'milliseconds')]

        def naive(self):
            return datetime(self.year, self.month, self.day, self.hour, self.minute, self.second,
                            self.milliseconds * 1000)

    class TIME_ZONE_INFORMATION(ctypes.Structure):
        _fields_ = [('bias', wintypes.LONG), ('standard_name', wintypes.WCHAR * 32),
                    ('standard_date', SYSTEMTIME), ('standard_bias', wintypes.LONG),
                    ('daylight_name', wintypes.WCHAR * 32), ('daylight_date', SYSTEMTIME),
                    ('daylight_bias', wintypes.LONG)]

    class DYNAMIC_TIME_ZONE_INFORMATION(ctypes.Structure):
        _fields_ = TIME_ZONE_INFORMATION._fields_ + [
            ('key_name', wintypes.WCHAR * 128), ('dynamic_daylight_time_disabled', wintypes.BOOLEAN)]

    @cache
    def windows_zones():
        """Every zone Windows keeps, by its key name in lower case, as Windows matches it."""
        zones = {}
        while True:
            found = DYNAMIC_TIME_ZONE_INFORMATION()
            if ctypes.windll.advapi32.EnumDynamicTimeZoneInformation(len(zones), ctypes.byref(found)):
                return zones
            zones[found.key_name.casefold()] = found

    @cache
    def windows_rules(name, year):
        """The rules Windows keeps for the zone in that year."""
        rules = TIME_ZONE_INFORMATION()
        if not ctypes.windll.kernel32.GetTimeZoneInformationForYear(
                year, ctypes.byref(windows_zones()[name]), ctypes.byref(rules)):
            raise ctypes.WinError()
        return rules

    def windows_offset(zone, moment):
        zones = windows_zones()
        name = zone.casefold() if zone.casefold() in zones else WINDOWS_NAME.get(zone.casefold())
        if name not in zones:
            raise ValueError(UNKNOWN.format(zone))
        # The rules of the year the moment falls in at the zone's own offset, as Windows PowerShell
        # picks them: at a new year the zone's rules may change. Windows counts to the millisecond:
        # the offset it finds is applied to the whole moment.
        utc = moment.astimezone(timezone.utc)
        rules = windows_rules(name, (utc - timedelta(minutes=zones[name].bias)).year)
        given = SYSTEMTIME(utc.year, utc.month, 0, utc.day, utc.hour, utc.minute, utc.second,
                           utc.microsecond // 1000)
        local = SYSTEMTIME()
        if not ctypes.windll.kernel32.SystemTimeToTzSpecificLocalTime(
                ctypes.byref(rules), ctypes.byref(given), ctypes.byref(local)):
            raise ctypes.WinError()
        return local.naive() - given.naive()


# Each Windows zone and its usual name: the row of territory "001" of the zone in Unicode CLDR's
# mapping, common/supplemental/windowsZones.xml (https://github.com/unicode-org/cldr), at commit
# c4bb2c1 of 9 October 2026, taken on 20 December 2026.
TABLE = {
    'Dateline Standard Time': 'Etc/GMT+12',
    'UTC-11': 'Etc/GMT+11',
    'Aleutian Standard Time': 'America/Adak',
    'Hawaiian Standard Time': 'Pacific/Honolulu',
    'Marquesas Standard Time': 'Pacific/Marquesas',
    'Alaskan Standard Time': 'America/Anchorage',
    'UTC-09': 'Etc/GMT+9',
    'Pacific Standard Time (Mexico)': 'America/Tijuana',
    'UTC-08': 'Etc/GMT+8',
    'Pacific Standard Time': 'America/Los_Angeles',
    'US Mountain Standard Time': 'America/Phoenix',
    'Mountain Standard Time (Mexico)': 'America/Mazatlan',
    'Mountain Standard Time': 'America/Denver',
    'British Columbia Standard Time': 'America/Vancouver',
    'Yukon Standard Time': 'America/Whitehorse',
    'Alberta Standard Time': 'America/Edmonton',
    'Central America Standard Time': 'America/Guatemala',
    'Central Standard Time': 'America/Chicago',
    'Easter Island Standard Time': 'Pacific/Easter',
    'Central Standard Time (Mexico)': 'America/Mexico_City',
    'Canada Central Standard Time': 'America/Regina',
    'Manitoba Standard Time': 'America/Winnipeg',
    'SA Pacific Standard Time': 'America/Bogota',
    'Eastern Standard Time (Mexico)': 'America/Cancun',
    'Eastern Standard Time': 'America/New_York',
    'Haiti Standard Time': 'America/Port-au-Prince',
    'Cuba Standard Time': 'America/Havana',
    'US Eastern Standard Time': 'America/Indianapolis',
    'Turks And Caicos Standard Time': 'America/Grand_Turk',
    'Paraguay Standard Time': 'America/Asuncion',
    'Atlantic Standard Time': 'America/Halifax',
    'Venezuela Standard Time': 'America/Caracas',
    'Central Brazilian Standard Time': 'America/Cuiaba',
    'SA Western Standard Time': 'America/La_Paz',
    'Pacific SA Standard Time': 'America/Santiago',
    'Newfoundland Standard Time': 'America/St_Johns',
    'Tocantins Standard Time': 'America/Araguaina',
    'E. South America Standard Time': 'America/Sao_Paulo',
    'SA Eastern Standard Time': 'America/Cayenne',
    'Argentina Standard Time': 'America/Buenos_Aires',
    'Greenland Standard Time': 'America/Godthab',
    'Montevideo Standard Time': 'America/Montevideo',
    'Magallanes Standard Time': 'America/Punta_Arenas',
    'Saint Pierre Standard Time': 'America/Miquelon',
    'Bahia Standard Time': 'America/Bahia',
    'UTC-02': 'Etc/GMT+2',
    'Azores Standard Time': 'Atlantic/Azores',
    'Cape Verde Standard Time': 'Atlantic/Cape_Verde',
    'UTC': 'Etc/UTC',
    'GMT Standard Time': 'Europe/London',
    'Greenwich Standard Time': 'Atlantic/Reykjavik',
    'Sao Tome Standard Time': 'Africa/Sao_Tome',
    'Morocco Standard Time': 'Africa/Casablanca',
    'W. Europe Standard Time': 'Europe/Berlin',
    'Central Europe Standard Time': 'Europe/Budapest',
    'Romance Standard Time': 'Europe/Paris',
    'Central European Standard Time': 'Europe/Warsaw',
    'W. Central Africa Standard Time': 'Africa/Lagos',
    'Jordan Standard Time': 'Asia/Amman',
    'GTB Standard Time': 'Europe/Bucharest',
    'Middle East Standard Time': 'Asia/Beirut',
    'Egypt Standard Time': 'Africa/Cairo',
    'E. Europe Standard Time': 'Europe/Chisinau',
    'Syria Standard Time': 'Asia/Damascus',
    'West Bank Standard Time': 'Asia/Hebron',
    'South Africa Standard Time': 'Africa/Johannesburg',
    'FLE Standard Time': 'Europe/Kiev',
    'Israel Standard Time': 'Asia/Jerusalem',
    'South Sudan Standard Time': 'Africa/Juba',
    'Kaliningrad Standard Time': 'Europe/Kaliningrad',
    'Sudan Standard Time': 'Africa/Khartoum',
    'Libya Standard Time': 'Africa/Tripoli',
    'Namibia Standard Time': 'Africa/Windhoek',
    'Arabic Standard Time': 'Asia/Baghdad',
    'Turkey Standard Time': 'Europe/Istanbul',
    'Arab Standard Time': 'Asia/Riyadh',
    'Belarus Standard Time': 'Europe/Minsk',
    'Russian Standard Time': 'Europe/Moscow',
    'E. Africa Standard Time': 'Africa/Nairobi',
    'Iran Standard Time': 'Asia/Tehran',
    'Arabian Standard Time': 'Asia/Dubai',
    'Astrakhan Standard Time': 'Europe/Astrakhan',
    'Azerbaijan Standard Time': 'Asia/Baku',
    'Russia Time Zone 3': 'Europe/Samara',
    'Mauritius Standard Time': 'Indian/Mauritius',
    'Saratov Standard Time': 'Europe/Saratov',
    'Georgian Standard Time': 'Asia/Tbilisi',
    'Volgograd Standard Time': 'Europe/Volgograd',
    'Caucasus Standard Time': 'Asia/Yerevan',
    'Afghanistan Standard Time': 'Asia/Kabul',
    'West Asia Standard Time': 'Asia/Tashkent',
    'Ekaterinburg Standard Time': 'Asia/Yekaterinburg',
    'Pakistan Standard Time': 'Asia/Karachi',
    'Qyzylorda Standard Time': 'Asia/Qyzylorda',
    'India Standard Time': 'Asia/Calcutta',
    'Sri Lanka Standard Time': 'Asia/Colombo',
    'Nepal Standard Time': 'Asia/Katmandu',
    'Central Asia Standard Time': 'Asia/Bishkek',
    'Bangladesh Standard Time': 'Asia/Dhaka',
    'Omsk Standard Time': 'Asia/Omsk',
    'Myanmar Standard Time': 'Asia/Rangoon',
    'SE Asia Standard Time': 'Asia/Bangkok',
    'Altai Standard Time': 'Asia/Barnaul',
    'W. Mongolia Standard Time': 'Asia/Hovd',
    'North Asia Standard Time': 'Asia/Krasnoyarsk',
    'N. Central Asia Standard Time': 'Asia/Novosibirsk',
    'Tomsk Standard Time': 'Asia/Tomsk',
    'China Standard Time': 'Asia/Shanghai',
    'North Asia East Standard Time': 'Asia/Irkutsk',
    'Singapore Standard Time': 'Asia/Singapore',
    'W. Australia Standard Time': 'Australia/Perth',
    'Taipei Standard Time': 'Asia/Taipei',
    'Ulaanbaatar Standard Time': 'Asia/Ulaanbaatar',
    'Aus Central W. Standard Time': 'Australia/Eucla',
    'Transbaikal Standard Time': 'Asia/Chita',
    'Tokyo Standard Time': 'Asia/Tokyo',
    'North Korea Standard Time': 'Asia/Pyongyang',
    'Korea Standard Time': 'Asia/Seoul',
    'Yakutsk Standard Time': 'Asia/Yakutsk',
    'Cen. Australia Standard Time': 'Australia/Adelaide',
    'AUS Central Standard Time': 'Australia/Darwin',
    'E. Australia Standard Time': 'Australia/Brisbane',
    'AUS Eastern Standard Time': 'Australia/Sydney',
    'West Pacific Standard Time': 'Pacific/Port_Moresby',
    'Tasmania Standard Time': 'Australia/Hobart',
    'Vladivostok Standard Time': 'Asia/Vladivostok',
    'Lord Howe Standard Time': 'Australia/Lord_Howe',
    'Bougainville Standard Time': 'Pacific/Bougainville',
    'Russia Time Zone 10': 'Asia/Srednekolymsk',
    'Magadan Standard Time': 'Asia/Magadan',
    'Norfolk Standard Time': 'Pacific/Norfolk',
    'Sakhalin Standard Time': 'Asia/Sakhalin',
    'Central Pacific Standard Time': 'Pacific/Guadalcanal',
    'Russia Time Zone 11': 'Asia/Kamchatka',
    'New Zealand Standard Time': 'Pacific/Auckland',
    'UTC+12': 'Etc/GMT-12',
    'Fiji Standard Time': 'Pacific/Fiji',
    'Chatham Islands Standard Time': 'Pacific/Chatham',
    'UTC+13': 'Etc/GMT-13',
    'Tonga Standard Time': 'Pacific/Tongatapu',
    'Samoa Standard Time': 'Pacific/Apia',
    'Line Islands Standard Time': 'Pacific/Kiritimati',
}

# The other names of each Windows zone, current spellings of renamed zones among them: every name
# that Unicode CLDR's alias data, common/bcp47/timezone.xml, lists for a zone the mapping above links
# to that Windows zone, in any territory, at the same commit. Each stands for its Windows zone, on
# Windows and on a Mac alike.
ALIASES = {
    'Dateline Standard Time': '',
    'UTC-11': 'Pacific/Midway Pacific/Niue Pacific/Pago_Pago Pacific/Samoa US/Samoa',
    'Aleutian Standard Time': 'America/Atka US/Aleutian',
    'Hawaiian Standard Time': 'Etc/GMT+10 HST Pacific/Johnston Pacific/Rarotonga Pacific/Tahiti US/Hawaii',
    'Marquesas Standard Time': '',
    'Alaskan Standard Time': 'America/Juneau America/Metlakatla America/Nome America/Sitka America/Yakutat US/Alaska',
    'UTC-09': 'Pacific/Gambier',
    'Pacific Standard Time (Mexico)': 'America/Ensenada America/Santa_Isabel Mexico/BajaNorte',
    'UTC-08': 'Pacific/Pitcairn',
    'Pacific Standard Time': 'US/Pacific US/Pacific-New',
    'US Mountain Standard Time': 'America/Creston America/Dawson_Creek America/Fort_Nelson America/Hermosillo Etc/GMT+7 MST US/Arizona',
    'Mountain Standard Time (Mexico)': 'Mexico/BajaSur',
    'Mountain Standard Time': 'America/Boise America/Cambridge_Bay America/Ciudad_Juarez America/Shiprock Navajo US/Mountain',
    'British Columbia Standard Time': 'Canada/Pacific',
    'Yukon Standard Time': 'America/Dawson Canada/Yukon',
    'Alberta Standard Time': 'America/Inuvik America/Yellowknife Canada/Mountain',
    'Central America Standard Time': 'America/Belize America/Costa_Rica America/El_Salvador America/Managua America/Tegucigalpa Etc/GMT+6 Pacific/Galapagos',
    'Central Standard Time': 'America/Indiana/Knox America/Indiana/Tell_City America/Knox_IN America/Matamoros America/Menominee America/North_Dakota/Beulah America/North_Dakota/Center America/North_Dakota/New_Salem America/Ojinaga America/Rankin_Inlet America/Resolute US/Central US/Indiana-Starke',
    'Easter Island Standard Time': 'Chile/EasterIsland',
    'Central Standard Time (Mexico)': 'America/Bahia_Banderas America/Chihuahua America/Merida America/Monterrey Mexico/General',
    'Canada Central Standard Time': 'America/Swift_Current Canada/East-Saskatchewan Canada/Saskatchewan',
    'Manitoba Standard Time': 'America/Rainy_River Canada/Central',
    'SA Pacific Standard Time': 'America/Atikokan America/Cayman America/Coral_Harbour America/Eirunepe America/Guayaquil America/Jamaica America/Lima America/Panama America/Porto_Acre America/Rio_Branco Brazil/Acre EST Etc/GMT+5 Jamaica',
    'Eastern Standard Time (Mexico)': '',
    'Eastern Standard Time': 'America/Detroit America/Indiana/Petersburg America/Indiana/Vincennes America/Indiana/Winamac America/Iqaluit America/Kentucky/Louisville America/Kentucky/Monticello America/Louisville America/Montreal America/Nassau America/Nipigon America/Pangnirtung America/Thunder_Bay America/Toronto Canada/Eastern US/Eastern US/Michigan',
    'Haiti Standard Time': '',
    'Cuba Standard Time': 'Cuba',
    'US Eastern Standard Time': 'America/Fort_Wayne America/Indiana/Indianapolis America/Indiana/Marengo America/Indiana/Vevay US/East-Indiana',
    'Turks And Caicos Standard Time': '',
    'Paraguay Standard Time': '',
    'Atlantic Standard Time': 'America/Glace_Bay America/Goose_Bay America/Moncton America/Thule Atlantic/Bermuda Canada/Atlantic',
    'Venezuela Standard Time': '',
    'Central Brazilian Standard Time': 'America/Campo_Grande',
    'SA Western Standard Time': 'America/Anguilla America/Antigua America/Aruba America/Barbados America/Blanc-Sablon America/Boa_Vista America/Curacao America/Dominica America/Grenada America/Guadeloupe America/Guyana America/Kralendijk America/Lower_Princes America/Manaus America/Marigot America/Martinique America/Montserrat America/Port_of_Spain America/Porto_Velho America/Puerto_Rico America/Santo_Domingo America/St_Barthelemy America/St_Kitts America/St_Lucia America/St_Thomas America/St_Vincent America/Tortola America/Virgin Brazil/West Etc/GMT+4',
    'Pacific SA Standard Time': 'Chile/Continental',
    'Newfoundland Standard Time': 'Canada/Newfoundland',
    'Tocantins Standard Time': '',
    'E. South America Standard Time': 'Brazil/East',
    'SA Eastern Standard Time': 'America/Belem America/Fortaleza America/Maceio America/Paramaribo America/Recife America/Santarem Antarctica/Palmer Antarctica/Rothera Atlantic/Stanley Etc/GMT+3',
    'Argentina Standard Time': 'America/Argentina/Buenos_Aires America/Argentina/Catamarca America/Argentina/ComodRivadavia America/Argentina/Cordoba America/Argentina/Jujuy America/Argentina/La_Rioja America/Argentina/Mendoza America/Argentina/Rio_Gallegos America/Argentina/Salta America/Argentina/San_Juan America/Argentina/San_Luis America/Argentina/Tucuman America/Argentina/Ushuaia America/Catamarca America/Cordoba America/Jujuy America/Mendoza America/Rosario',
    'Greenland Standard Time': 'America/Nuuk',
    'Montevideo Standard Time': '',
    'Magallanes Standard Time': 'America/Coyhaique',
    'Saint Pierre Standard Time': '',
    'Bahia Standard Time': '',
    'UTC-02': 'America/Noronha Atlantic/South_Georgia Brazil/DeNoronha',
    'Azores Standard Time': 'America/Scoresbysund',
    'Cape Verde Standard Time': 'Etc/GMT+1',
    'UTC': 'Etc/GMT Etc/GMT+0 Etc/GMT-0 Etc/GMT0 Etc/Greenwich Etc/UCT Etc/Universal Etc/Zulu GMT GMT+0 GMT-0 GMT0 Greenwich UCT UTC Universal Zulu',
    'GMT Standard Time': 'Atlantic/Canary Atlantic/Faeroe Atlantic/Faroe Atlantic/Madeira Eire Europe/Belfast Europe/Dublin Europe/Guernsey Europe/Isle_of_Man Europe/Jersey Europe/Lisbon GB GB-Eire Portugal WET',
    'Greenwich Standard Time': 'Africa/Abidjan Africa/Accra Africa/Bamako Africa/Banjul Africa/Bissau Africa/Conakry Africa/Dakar Africa/Freetown Africa/Lome Africa/Monrovia Africa/Nouakchott Africa/Ouagadougou Africa/Timbuktu America/Danmarkshavn Atlantic/St_Helena Iceland',
    'Sao Tome Standard Time': '',
    'Morocco Standard Time': 'Africa/El_Aaiun',
    'W. Europe Standard Time': 'Arctic/Longyearbyen Atlantic/Jan_Mayen Europe/Amsterdam Europe/Andorra Europe/Busingen Europe/Gibraltar Europe/Luxembourg Europe/Malta Europe/Monaco Europe/Oslo Europe/Rome Europe/San_Marino Europe/Stockholm Europe/Vaduz Europe/Vatican Europe/Vienna Europe/Zurich',
    'Central Europe Standard Time': 'Europe/Belgrade Europe/Bratislava Europe/Ljubljana Europe/Podgorica Europe/Prague Europe/Tirane',
    'Romance Standard Time': 'Africa/Ceuta CET Europe/Brussels Europe/Copenhagen Europe/Madrid MET',
    'Central European Standard Time': 'Europe/Sarajevo Europe/Skopje Europe/Zagreb Poland',
    'W. Central Africa Standard Time': 'Africa/Algiers Africa/Bangui Africa/Brazzaville Africa/Douala Africa/Kinshasa Africa/Libreville Africa/Luanda Africa/Malabo Africa/Ndjamena Africa/Niamey Africa/Porto-Novo Africa/Tunis Etc/GMT-1',
    'Jordan Standard Time': '',
    'GTB Standard Time': 'Asia/Famagusta Asia/Nicosia EET Europe/Athens Europe/Nicosia',
    'Middle East Standard Time': '',
    'Egypt Standard Time': 'Egypt',
    'E. Europe Standard Time': 'Europe/Tiraspol',
    'Syria Standard Time': '',
    'West Bank Standard Time': 'Asia/Gaza',
    'South Africa Standard Time': 'Africa/Blantyre Africa/Bujumbura Africa/Gaborone Africa/Harare Africa/Kigali Africa/Lubumbashi Africa/Lusaka Africa/Maputo Africa/Maseru Africa/Mbabane Etc/GMT-2',
    'FLE Standard Time': 'Europe/Helsinki Europe/Kyiv Europe/Mariehamn Europe/Riga Europe/Sofia Europe/Tallinn Europe/Uzhgorod Europe/Vilnius Europe/Zaporozhye',
    'Israel Standard Time': 'Asia/Tel_Aviv Israel',
    'South Sudan Standard Time': '',
    'Kaliningrad Standard Time': '',
    'Sudan Standard Time': '',
    'Libya Standard Time': 'Libya',
    'Namibia Standard Time': '',
    'Arabic Standard Time': '',
    'Turkey Standard Time': 'Asia/Istanbul Turkey',
    'Arab Standard Time': 'Asia/Aden Asia/Bahrain Asia/Kuwait Asia/Qatar',
    'Belarus Standard Time': '',
    'Russian Standard Time': 'Europe/Kirov Europe/Simferopol W-SU',
    'E. Africa Standard Time': 'Africa/Addis_Ababa Africa/Asmara Africa/Asmera Africa/Dar_es_Salaam Africa/Djibouti Africa/Kampala Africa/Mogadishu Antarctica/Syowa Etc/GMT-3 Indian/Antananarivo Indian/Comoro Indian/Mayotte',
    'Iran Standard Time': 'Iran',
    'Arabian Standard Time': 'Asia/Muscat Etc/GMT-4',
    'Astrakhan Standard Time': 'Europe/Ulyanovsk',
    'Azerbaijan Standard Time': '',
    'Russia Time Zone 3': '',
    'Mauritius Standard Time': 'Indian/Mahe Indian/Reunion',
    'Saratov Standard Time': '',
    'Georgian Standard Time': '',
    'Volgograd Standard Time': '',
    'Caucasus Standard Time': '',
    'Afghanistan Standard Time': '',
    'West Asia Standard Time': 'Antarctica/Mawson Asia/Almaty Asia/Aqtau Asia/Aqtobe Asia/Ashgabat Asia/Ashkhabad Asia/Atyrau Asia/Dushanbe Asia/Oral Asia/Qostanay Asia/Samarkand Etc/GMT-5 Indian/Kerguelen Indian/Maldives',
    'Ekaterinburg Standard Time': '',
    'Pakistan Standard Time': '',
    'Qyzylorda Standard Time': '',
    'India Standard Time': 'Asia/Kolkata',
    'Sri Lanka Standard Time': '',
    'Nepal Standard Time': 'Asia/Kathmandu',
    'Central Asia Standard Time': 'Antarctica/Vostok Asia/Kashgar Asia/Urumqi Etc/GMT-6 Indian/Chagos',
    'Bangladesh Standard Time': 'Asia/Dacca Asia/Thimbu Asia/Thimphu',
    'Omsk Standard Time': '',
    'Myanmar Standard Time': 'Asia/Yangon Indian/Cocos',
    'SE Asia Standard Time': 'Antarctica/Davis Asia/Ho_Chi_Minh Asia/Jakarta Asia/Phnom_Penh Asia/Pontianak Asia/Saigon Asia/Vientiane Etc/GMT-7 Indian/Christmas',
    'Altai Standard Time': '',
    'W. Mongolia Standard Time': '',
    'North Asia Standard Time': 'Asia/Novokuznetsk',
    'N. Central Asia Standard Time': '',
    'Tomsk Standard Time': '',
    'China Standard Time': 'Asia/Chongqing Asia/Chungking Asia/Harbin Asia/Hong_Kong Asia/Macao Asia/Macau Hongkong PRC',
    'North Asia East Standard Time': '',
    'Singapore Standard Time': 'Asia/Brunei Asia/Kuala_Lumpur Asia/Kuching Asia/Makassar Asia/Manila Asia/Ujung_Pandang Etc/GMT-8 Singapore',
    'W. Australia Standard Time': 'Australia/West',
    'Taipei Standard Time': 'ROC',
    'Ulaanbaatar Standard Time': 'Asia/Choibalsan Asia/Ulan_Bator',
    'Aus Central W. Standard Time': '',
    'Transbaikal Standard Time': '',
    'Tokyo Standard Time': 'Asia/Dili Asia/Jayapura Etc/GMT-9 Japan Pacific/Palau',
    'North Korea Standard Time': '',
    'Korea Standard Time': 'ROK',
    'Yakutsk Standard Time': 'Asia/Khandyga',
    'Cen. Australia Standard Time': 'Australia/Broken_Hill Australia/South Australia/Yancowinna',
    'AUS Central Standard Time': 'Australia/North',
    'E. Australia Standard Time': 'Australia/Lindeman Australia/Queensland',
    'AUS Eastern Standard Time': 'Australia/ACT Australia/Canberra Australia/Melbourne Australia/NSW Australia/Victoria',
    'West Pacific Standard Time': 'Antarctica/DumontDUrville Etc/GMT-10 Pacific/Chuuk Pacific/Guam Pacific/Saipan Pacific/Truk Pacific/Yap',
    'Tasmania Standard Time': 'Antarctica/Macquarie Australia/Currie Australia/Tasmania',
    'Vladivostok Standard Time': 'Asia/Ust-Nera',
    'Lord Howe Standard Time': 'Australia/LHI',
    'Bougainville Standard Time': '',
    'Russia Time Zone 10': '',
    'Magadan Standard Time': '',
    'Norfolk Standard Time': '',
    'Sakhalin Standard Time': '',
    'Central Pacific Standard Time': 'Antarctica/Casey Etc/GMT-11 Pacific/Efate Pacific/Kosrae Pacific/Noumea Pacific/Pohnpei Pacific/Ponape',
    'Russia Time Zone 11': 'Asia/Anadyr',
    'New Zealand Standard Time': 'Antarctica/McMurdo Antarctica/South_Pole NZ',
    'UTC+12': 'Kwajalein Pacific/Funafuti Pacific/Kwajalein Pacific/Majuro Pacific/Nauru Pacific/Tarawa Pacific/Wake Pacific/Wallis',
    'Fiji Standard Time': '',
    'Chatham Islands Standard Time': 'NZ-CHAT',
    'UTC+13': 'Pacific/Enderbury Pacific/Fakaofo Pacific/Kanton',
    'Tonga Standard Time': '',
    'Samoa Standard Time': '',
    'Line Islands Standard Time': 'Etc/GMT-14',
}
NAMES = {windows: (windows, usual, *ALIASES[windows].split()) for windows, usual in TABLE.items()}
USUAL_NAME = {name.casefold(): TABLE[windows] for windows, names in NAMES.items() for name in names}
WINDOWS_NAME = {name.casefold(): windows.casefold() for windows, names in NAMES.items() for name in names}
