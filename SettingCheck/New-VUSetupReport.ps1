
#Requires -Version 7.0

<#
.SYNOPSIS
    Erstellt eine Markdown-Setup-Dokumentation
    aus einem VU+ VTi-Konfigurationsbackup.

.DESCRIPTION
    Kompatibel mit PowerShell 7 unter macOS,
    Windows und Linux (tar erforderlich).

.EXAMPLE
    ./New-VUSetupReport.ps1
#>

[CmdletBinding()]
param(
    [string]$BackupPath = "",
    [string]$OutputPath = (
        Join-Path $HOME "Downloads/VU-Duo4K-Setup.md"
    )
)

$ErrorActionPreference = "Stop"

# ================================================
# Backup automatisch ermitteln
# ================================================

if (-not $BackupPath) {
    $Backup = Get-ChildItem `
        -Path (Join-Path $HOME "Downloads/config-backup") `
        -Filter "vuduo4k-config-*.tar.gz" `
        -File |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1

    if (-not $Backup) {
        throw "Kein VU+ Konfigurationsbackup gefunden."
    }

    $BackupPath = $Backup.FullName
}

$BackupPath = (Resolve-Path -LiteralPath $BackupPath).Path
$Backup = Get-Item -LiteralPath $BackupPath

Get-Command tar -ErrorAction Stop | Out-Null

Write-Host "Analysiere VU+ Backup ..." -ForegroundColor Cyan
Write-Host $BackupPath

$Entries = @( & tar -tzf $BackupPath )

if ($LASTEXITCODE -ne 0) {
    throw "Das Backup-Archiv konnte nicht gelesen werden."
}

$Report = [System.Collections.Generic.List[string]]::new()

# ================================================
# Hilfsfunktionen
# ================================================

function Add-Line {
    param([string]$Text = "")
    $Report.Add($Text)
}

function Add-Section {
    param([string]$Title)

    Add-Line
    Add-Line "## $Title"
    Add-Line
}

function Get-ArchiveFile {
    param([string]$Path)

    $Entry = $Entries |
        Where-Object {
            ($_ -replace '^\./', '') -eq $Path
        } |
        Select-Object -First 1

    if ($Entry) {
        $Content = @( & tar -xOzf $BackupPath $Entry )

        if ($LASTEXITCODE -ne 0) {
            throw "Archivdatei nicht lesbar: $Path"
        }

        return $Content
    }
}

function Protect-Value {
    param(
        [string]$Key,
        [string]$Value
    )

    $Sensitive = '(?i)passw|passwd|secret|token|credential|' +
                 'private.?key|api.?key|auth|username|' +
                 'login|(^|[._])user($|[._])|pin|cookie'

    if ($Key -match $Sensitive) {
        return "[AUSGEBLENDET]"
    }

    if ($Value -match '://[^/\s]+@') {
        return "[URL MIT ZUGANGSDATEN AUSGEBLENDET]"
    }

    return $Value
}

function ConvertTo-MdCell {
    param([string]$Value)

    return ($Value `
        -replace '\|', '\|' `
        -replace '[\r\n]+', ' ' `
        -replace '<', '&lt;' `
        -replace '>', '&gt;')
}

function Add-TableRow {
    param(
        [string]$Key,
        [string]$Value
    )

    $Key = ConvertTo-MdCell $Key
    $Value = ConvertTo-MdCell $Value

    Add-Line "| $Key | $Value |"
}

function Add-CodeSection {
    param(
        [string]$Title,
        [string]$Content
    )

    Add-Line "### $Title"
    Add-Line
    Add-Line '~~~~text'
    Add-Line $Content
    Add-Line '~~~~'
    Add-Line
}

# ================================================
# Enigma2-Einstellungen einlesen
# ================================================

$Settings = [ordered]@{}

$RawSettings = @(
    Get-ArchiveFile "etc/enigma2/settings"
)

if ($RawSettings.Count -eq 0) {
    throw "etc/enigma2/settings fehlt im Backup."
}

foreach ($Line in $RawSettings) {
    if ($Line -match '^([^=]+)=(.*)$') {
        $Settings[$Matches[1]] = $Matches[2]
    }
}

function Add-SettingsTable {
    param(
        [string]$Title,
        [string]$Pattern
    )

    Add-Line "### $Title"
    Add-Line

    $Keys = @(
        $Settings.Keys |
        Where-Object { $_ -match $Pattern } |
        Sort-Object
    )

    if ($Keys.Count -eq 0) {
        Add-Line "*Keine expliziten Einstellungen im Backup gefunden.*"
        Add-Line
        return
    }

    Add-Line "| Parameter | Gesicherter Wert |"
    Add-Line "|---|---|"

    foreach ($Key in $Keys) {
        $Value = Protect-Value $Key $Settings[$Key]
        Add-TableRow $Key $Value
    }

    Add-Line
}

# ================================================
# 01 - Deckblatt und Backup-Informationen
# ================================================

$Hostname = (Get-ArchiveFile "etc/hostname") -join ""
$Version = (Get-ArchiveFile "etc/vtiversion.info") -join ""
$Timezone = (Get-ArchiveFile "etc/timezone") -join ""

$Checksum = (
    Get-FileHash -LiteralPath $BackupPath -Algorithm SHA256
).Hash

Add-Line "# VU+ Duo 4K"
Add-Line "# Setup- und Wiederherstellungshandbuch"
Add-Line
Add-Line "> Automatisch aus dem Konfigurationsbackup erstellt."
Add-Line
Add-Line "---"

Add-Section "01 - Systemübersicht"

Add-Line "| Eigenschaft | Wert |"
Add-Line "|---|---|"

Add-TableRow "Receiver" "VU+ Duo 4K"
Add-TableRow "Hostname" $Hostname
Add-TableRow "Firmware" $Version
Add-TableRow "Zeitzone" $Timezone
Add-TableRow "Backup-Datei" $Backup.Name
Add-TableRow "Archivgröße" "$($Backup.Length) Bytes"
Add-TableRow "SHA256" $Checksum
Add-TableRow "Bericht erstellt" (
    Get-Date -Format "dd.MM.yyyy HH:mm:ss"
)

Add-TableRow "Enigma2-Parameter" "$($Settings.Count)"

Add-Line
Add-Line "> Nicht gespeicherte Standardwerte können nicht aus"
Add-Line "> dem Backup rekonstruiert werden."

Add-SettingsTable "Sprache und Region" `
    '^config\.(osd|timezone|misc\.language)\.'

# ================================================
# 02 - Satelliten und Tuner
# ================================================

Add-Section "02 - Satellitenanlage und FBC-Tuner"

Add-Line "Menü: Einstellungen → Kanalsuche → Tuner-Konfiguration"
Add-Line

$Tuners = @(
    foreach ($Key in $Settings.Keys) {
        if ($Key -match '^config\.Nims\.(\d+)\.') {
            [int]$Matches[1]
        }
    }
) | Sort-Object -Unique

foreach ($Tuner in $Tuners) {
    $TunerName = [char](65 + $Tuner)

    Add-SettingsTable "Tuner $TunerName (NIM $Tuner)" `
        "^config\.Nims\.$Tuner\."
}

Add-SettingsTable "LNB, DiSEqC, Unicable und SCR" `
    '(?i)^config\.Nims\..*(lnb|diseqc|unicable|scr|satellite|lof|usals)'

Add-Line "### Erkannte Satellitenpositionen"
Add-Line

$Satellites = [System.Collections.Generic.List[int]]::new()

foreach ($Key in $Settings.Keys) {

    if ($Key -match '^config\.Nims\.\d+\.advanced\.sat\.(\d+)\.') {
        $Position = [int]$Matches[1]

        if ($Position -lt 3600) {
            $Satellites.Add($Position)
        }
    }

    if ($Key -match '^config\.Nims\.\d+\.diseqc[A-D]$') {
        if ($Settings[$Key] -match '^\d{1,4}$') {
            $Position = [int]$Settings[$Key]

            if ($Position -lt 3600) {
                $Satellites.Add($Position)
            }
        }
    }
}

$SatXml = @(
    Get-ArchiveFile "etc/tuxbox/satellites.xml"
) -join "`n"

$SatNames = @{}

if ($SatXml) {
    try {
        $XmlConfig = [System.Xml.XmlReaderSettings]::new()
        $XmlConfig.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
        $XmlConfig.XmlResolver = $null

        $StringReader = [System.IO.StringReader]::new($SatXml)

        $Reader = [System.Xml.XmlReader]::Create(
            $StringReader, $XmlConfig
        )

        $Xml = [System.Xml.XmlDocument]::new()
        $Xml.XmlResolver = $null
        $Xml.Load($Reader)
        $Reader.Dispose()
        $StringReader.Dispose()

        foreach ($Sat in $Xml.SelectNodes("//sat")) {
            $Position = [int]$Sat.GetAttribute("position")

            if ($Position -lt 0) {
                $Position = 3600 + $Position
            }

            $SatNames[$Position] = $Sat.GetAttribute("name")
        }
    }
    catch {
        Add-Line "*Satellitendatenbank konnte nicht ausgewertet werden.*"
    }
}

Add-Line "| Orbitalposition | Satellit |"
Add-Line "|---|---|"

foreach ($Position in ($Satellites | Sort-Object -Unique)) {

    $Direction = "Ost"
    $Degrees = $Position / 10

    if ($Position -gt 1800) {
        $Degrees = (3600 - $Position) / 10
        $Direction = "West"
    }

    $Name = if ($SatNames.ContainsKey($Position)) {
        $SatNames[$Position]
    } else {
        "Nicht eindeutig identifiziert"
    }

    Add-TableRow "$Degrees° $Direction" $Name
}

Add-Line
Add-Line "> Erkannte Positionen sind nicht automatisch ein"
Add-Line "> Nachweis für tatsächlich angeschlossene Satelliten."

# ================================================
# 03 - Senderlisten und Bouquets
# ================================================

Add-Section "03 - Senderlisten und Bouquets"

$Bouquets = @(
    $Entries |
    ForEach-Object { $_ -replace '^\./', '' } |
    Where-Object {
        $_ -match '^etc/enigma2/userbouquet\..+\.(tv|radio)$'
    } |
    Sort-Object -Unique
)

Add-Line "| Bouquet | Typ | Service-Einträge | Datei |"
Add-Line "|---|---|---:|---|"

foreach ($Bouquet in $Bouquets) {

    $Lines = @(Get-ArchiveFile $Bouquet)

    $Name = $Lines |
        Where-Object { $_ -match '^#NAME ' } |
        Select-Object -First 1

    $Name = $Name -replace '^#NAME\s+', ''

    if (-not $Name) {
        $Name = Split-Path $Bouquet -Leaf
    }

    $Count = @(
        $Lines | Where-Object { $_ -match '^#SERVICE ' }
    ).Count

    $Type = if ($Bouquet -match '\.radio$') {
        "Radio"
    } else {
        "TV"
    }

    $Name = ConvertTo-MdCell $Name
    $File = Split-Path $Bouquet -Leaf

    Add-Line "| $Name | $Type | $Count | $File |"
}

Add-Line
Add-Line "### Senderlisten-Dateien"
Add-Line

foreach ($File in @(
    "etc/enigma2/lamedb",
    "etc/enigma2/bouquets.tv",
    "etc/enigma2/bouquets.radio",
    "etc/enigma2/timers.xml",
    "etc/tuxbox/satellites.xml"
)) {
    if ($Entries -contains $File -or $Entries -contains "./$File") {
        Add-Line "- [x] $File vorhanden"
    } else {
        Add-Line "- [ ] $File nicht gefunden"
    }
}

# ================================================
# 04 - Bild und HDMI
# ================================================

Add-Section "04 - Bild und HDMI"

Add-Line "Menü: Einstellungen → System → A/V-Einstellungen"
Add-Line

Add-SettingsTable "Videoausgabe" `
    '^config\.av\.(video|aspect|policy|hdmi|hdr|color|edid)'

Add-SettingsTable "Weitere AV-Einstellungen" `
    '^config\.av\.'

# ================================================
# 05 - Audio
# ================================================

Add-Section "05 - Audio"

Add-SettingsTable "Audio und Downmix" `
    '(?i)^config\.av\..*(audio|ac3|aac|dts|pcm|downmix|volume|delay)'

Add-SettingsTable "Audio-Sprachauswahl" `
    '^config\.autolanguage\.'

# ================================================
# 06 - Netzwerk
# ================================================

Add-Section "06 - Netzwerk"

Add-Line "Menü: Einstellungen → System → Netzwerk"
Add-Line

Add-SettingsTable "Enigma2-Netzwerkparameter" `
    '^config\.(network|networkbrowser)\.'

$Interfaces = @(
    Get-ArchiveFile "etc/network/interfaces"
)

$SafeInterfaces = @(
    $Interfaces | Where-Object {
        $_ -match '^\s*(auto|allow-hotplug|iface|address|netmask|gateway|broadcast|network|dns-nameservers)\s+'
    }
)

Add-CodeSection "Netzwerkschnittstellen" `
    ($SafeInterfaces -join "`n")

$Dns = @(
    Get-ArchiveFile "etc/resolv.conf" |
    Where-Object { $_ -match '^\s*nameserver\s+' }
)

Add-CodeSection "DNS-Server" ($Dns -join "`n")

# ================================================
# 07 - NAS und Netzwerkfreigaben
# ================================================

Add-Section "07 - NAS und Netzwerkfreigaben"

Add-Line "| Konfigurationsdatei | Vorhanden |"
Add-Line "|---|---|"

$NasFiles = @(
    "etc/auto.network_vti",
    "etc/auto.network",
    "etc/auto.master",
    "etc/auto.smb",
    "etc/enigma2/automounts.xml",
    "etc/samba/smb.conf"
)

foreach ($File in $NasFiles) {
    $Status = if (
        $Entries -contains $File -or
        $Entries -contains "./$File"
    ) {
        "Ja"
    } else {
        "Nein"
    }

    Add-TableRow $File $Status
}

Add-Line

$MountXml = @(
    Get-ArchiveFile "etc/enigma2/automounts.xml"
) -join "`n"

# Nur explizit erlaubte XML-Felder dokumentieren.
if ($MountXml) {
    try {
        $Options = [System.Xml.XmlReaderSettings]::new()
        $Options.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
        $Options.XmlResolver = $null

        $Reader = [System.Xml.XmlReader]::Create(
            [System.IO.StringReader]::new($MountXml),
            $Options
        )

        $Xml = [System.Xml.XmlDocument]::new()
        $Xml.XmlResolver = $null
        $Xml.Load($Reader)
        $Reader.Dispose()

        Add-Line "| Freigabe | Server | Pfad | Protokoll | Aktiv |"
        Add-Line "|---|---|---|---|---|"

        foreach ($Mount in $Xml.SelectNodes("//mount")) {
            $Fields = foreach ($Field in @(
                "sharename", "ip", "sharedir", "active"
            )) {
                $Node = $Mount.SelectSingleNode($Field)

                if ($Node) {
                    ConvertTo-MdCell (
                        Protect-Value $Field $Node.InnerText
                    )
                } else {
                    "-"
                }
            }

            $Protocol = ConvertTo-MdCell $Mount.ParentNode.Name

            Add-Line "| $($Fields[0]) | $($Fields[1]) | $($Fields[2]) | $Protocol | $($Fields[3]) |"
        }
    }
    catch {
        Add-Line "*NAS-XML konnte nicht analysiert werden.*"
    }
}

Add-Line
Add-Line "> NAS-Passwörter werden nicht dokumentiert."

# ================================================
# 08 - Festplatte und Aufnahmen
# ================================================

Add-Section "08 - Festplatte und Aufnahmen"

Add-SettingsTable "Aufnahmeparameter" `
    '^config\.(recording|movielist)\.'

Add-SettingsTable "Aufnahmeverzeichnisse" `
    '(?i)^config\.usage\..*(path|dir|movie|record)'

Add-SettingsTable "Timeshift" `
    '^config\.timeshift\.'

Add-SettingsTable "Festplatteneinstellungen" `
    '^config\.(hdd|storage)\.'

Add-Line "### Dateisysteme"
Add-Line

Add-Line "| Gerät | Mountpoint | Dateisystem |"
Add-Line "|---|---|---|"

foreach ($Line in @(Get-ArchiveFile "etc/fstab")) {
    if ($Line -match '^\s*(?!#)(\S+)\s+(\S+)\s+(\S+)') {

        $Device = Protect-Value "device" $Matches[1]
        $MountPoint = $Matches[2]
        $FileSystem = $Matches[3]

        Add-Line "| $(ConvertTo-MdCell $Device) | $(ConvertTo-MdCell $MountPoint) | $(ConvertTo-MdCell $FileSystem) |"
    }
}

# ================================================
# 09 - EPG
# ================================================

Add-Section "09 - Elektronischer Programmführer"

Add-SettingsTable "EPG und EPGRefresh" `
    '(?i)^config\..*epg'

# ================================================
# 10 - HDMI-CEC
# ================================================

Add-Section "10 - HDMI-CEC"

Add-SettingsTable "HDMI-Gerätesteuerung" `
    '(?i)^config\..*hdmicec'

# ================================================
# 11 - Energie und Standby
# ================================================

Add-Section "11 - Energiemanagement"

Add-SettingsTable "Standby und Ausschaltverhalten" `
    '(?i)^config\..*(standby|shutdown|wakeup|sleep|power)'

# ================================================
# 12 - Webinterface und Streaming
# ================================================

Add-Section "12 - OpenWebif und Streaming"

Add-SettingsTable "OpenWebif" `
    '(?i)^config\.plugins\..*(openwebif|webinterface)'

Add-SettingsTable "Streaming und Transcoding" `
    '(?i)^config\..*(stream|transcod|satip)'

# ================================================
# 13 - Plugins
# ================================================

Add-Section "13 - Plugins"

Add-Line "Die Liste zeigt Plugins mit gespeicherten"
Add-Line "Enigma2-Einstellungen, nicht alle installierten Pakete."
Add-Line

$Plugins = @(
    foreach ($Key in $Settings.Keys) {
        if ($Key -match '^config\.plugins\.([^.]+)\.') {
            $Matches[1]
        }
    }
) | Sort-Object -Unique

foreach ($Plugin in $Plugins) {
    $Escaped = [regex]::Escape($Plugin)

    Add-SettingsTable $Plugin `
        "^config\.plugins\.$Escaped\."
}

# ================================================
# 14 - OSCam und weitere CAM-Konfiguration
# ================================================

Add-Section "14 - OSCam und CAM-Konfiguration"

Add-Line "| Konfigurationsdatei | Vorhanden |"
Add-Line "|---|---|"

foreach ($File in @(
    "etc/tuxbox/config/oscam.conf",
    "etc/tuxbox/config/oscam.server",
    "etc/tuxbox/config/oscam.user",
    "etc/tuxbox/config/oscam.srvid2",
    "usr/keys/gbox.cfg",
    "usr/keys/softcam.cfg"
)) {
    $Status = if (
        $Entries -contains $File -or
        $Entries -contains "./$File"
    ) {
        "Ja"
    } else {
        "Nein"
    }

    Add-TableRow $File $Status
}

Add-Line

# Ausschließlich unkritische, erlaubte Parameter.
$AllowedCamKeys = @(
    "protocol",
    "enable",
    "group",
    "services",
    "caid",
    "ident",
    "detect",
    "mhz",
    "cardmhz",
    "fallback",
    "clienttimeout",
    "fallbacktimeout",
    "nice",
    "logfile",
    "httpport"
)

foreach ($File in @("oscam.conf", "oscam.server")) {

    Add-Line "### $File"
    Add-Line
    Add-Line "| Parameter | Wert |"
    Add-Line "|---|---|"

    foreach ($Line in @(
        Get-ArchiveFile "etc/tuxbox/config/$File"
    )) {
        if ($Line -match '^\s*\[([^\]]+)\]') {
            Add-TableRow "Abschnitt" $Matches[1]
        }
        elseif ($Line -match '^\s*([^=]+?)\s*=\s*(.*)$') {

            $Key = $Matches[1].Trim()
            $Value = $Matches[2].Trim()

            if ($Key -in $AllowedCamKeys) {
                Add-TableRow $Key (
                    Protect-Value $Key $Value
                )
            }
        }
    }

    Add-Line
}

Add-Line "> Zugangsdaten und kryptografische Schlüssel"
Add-Line "> müssen separat aus dem geschützten Backup"
Add-Line "> wiederhergestellt werden."

# ================================================
# 15 - Automatisierung
# ================================================

Add-Section "15 - Automatisierung und Skripte"

Add-Line "### Gesicherte Skripte"
Add-Line

$Scripts = $Entries |
    Where-Object {
        $_ -match '^(?:\./)?(usr/script/|etc/enigma2/events/).+\.sh$'
    } |
    Sort-Object

foreach ($Script in $Scripts) {
    Add-Line "- $Script"
}

Add-Line
Add-Line "### Cronjobs"
Add-Line

$Cron = @(Get-ArchiveFile "etc/cron/crontabs/root")

$CronCount = @(
    $Cron | Where-Object { $_ -match '^\s*(\d|\*|@)' }
).Count

Add-Line "Gesicherte Cronjob-Einträge: $CronCount"
Add-Line
Add-Line "Quelle: etc/cron/crontabs/root"
Add-Line
Add-Line "> Cronjob-Befehle werden wegen möglicher"
Add-Line "> eingebetteter Zugangsdaten nicht ausgegeben."

# ================================================
# 16 - Wiederherstellung
# ================================================

Add-Section "16 - Wiederherstellung des Receivers"

Add-Line @'
### Vollständige Wiederherstellung

1. Passendes VTi-Image für die VU+ Duo 4K verwenden.
2. USB-Stick mit FAT32 formatieren.
3. Gesicherten Ordner vuplus auf den Stick kopieren.
4. Receiver am Netzschalter ausschalten.
5. USB-Stick anschließen.
6. Receiver einschalten und Flash-Anzeige beachten.
7. Flashvorgang gemäß Geräteanleitung bestätigen.
8. Flashvorgang keinesfalls unterbrechen.
9. Nach dem Neustart alle Funktionen überprüfen.

### Manuelle Neueinrichtung

1. Sprache und Zeitzone einstellen.
2. Tuner entsprechend Abschnitt 02 konfigurieren.
3. Empfang und Signalqualität kontrollieren.
4. Senderlisten und Bouquets importieren.
5. Bild- und Audioeinstellungen übernehmen.
6. Netzwerk konfigurieren.
7. NAS-Freigaben wieder einrichten.
8. Aufnahmeverzeichnisse konfigurieren.
9. Plugins installieren und Einstellungen übernehmen.
10. Webinterface und Streaming testen.

### Wichtige Hinweise

- Keine komplette alte /etc-Konfiguration ungeprüft
  über eine neuere Firmware kopieren.
- Das eMMC-Rohbackup ist kein natives USB-Flashimage.
- Nicht dokumentierte Standardwerte müssen anhand
  der Firmware beziehungsweise am Gerät geprüft werden.
'@

# ================================================
# 17 - Funktionsprüfung
# ================================================

Add-Section "17 - Checkliste nach Wiederherstellung"

$Checks = @(
    "Receiver startet fehlerfrei",
    "Firmware-Version kontrolliert",
    "Sprache und Zeitzone korrekt",
    "Satelliten und LNB korrekt eingestellt",
    "Alle verwendeten FBC-Tuner funktionieren",
    "DiSEqC beziehungsweise Unicable funktioniert",
    "Signalstärke und Signalqualität geprüft",
    "TV-Sender funktionieren",
    "Radio-Sender funktionieren",
    "Bouquets und Favoriten vorhanden",
    "UHD-Sender funktionieren",
    "Bildauflösung und HDR korrekt",
    "Audioausgabe korrekt",
    "HDMI-CEC funktioniert",
    "Netzwerkverbindung funktioniert",
    "NAS-Freigaben erreichbar",
    "Festplatte eingebunden",
    "Aufnahme und Timeshift funktionieren",
    "Aufnahmetimer vorhanden",
    "EPG wird aktualisiert",
    "OpenWebif erreichbar",
    "Streaming funktioniert",
    "Benötigte Plugins installiert",
    "Standby funktioniert",
    "Neues Konfigurationsbackup erstellt"
)

foreach ($Check in $Checks) {
    Add-Line "- [ ] $Check"
}

# ================================================
# 18 - Technischer Anhang
# ================================================

Add-Section "18 - Gesicherte Enigma2-Parameter"

Add-Line "> Technischer Referenzanhang mit allen gespeicherten"
Add-Line "> Enigma2-Parametern. Bekannte sensible Werte sind"
Add-Line "> ausgeblendet. Vor Weitergabe manuell prüfen."
Add-Line

Add-Line "| Parameter | Wert |"
Add-Line "|---|---|"

foreach ($Key in ($Settings.Keys | Sort-Object)) {
    Add-TableRow $Key (
        Protect-Value $Key $Settings[$Key]
    )
}

Add-Line
Add-Line "---"
Add-Line
Add-Line "*Automatisch generierte VU+ Setup-Dokumentation.*"

# ================================================
# Markdown-Datei speichern
# ================================================

$OutputPath = [System.IO.Path]::GetFullPath($OutputPath)
$OutputDirectory = Split-Path $OutputPath -Parent

New-Item `
    -ItemType Directory `
    -Path $OutputDirectory `
    -Force | Out-Null

$Report | Set-Content `
    -LiteralPath $OutputPath `
    -Encoding utf8

Write-Host ""
Write-Host "Setup-Dokumentation erstellt!" -ForegroundColor Green
Write-Host ""
Write-Host "Backup:     $BackupPath"
Write-Host "Ausgabe:    $OutputPath"
Write-Host "Firmware:   $Version"
Write-Host "Parameter:  $($Settings.Count)"
Write-Host "Bouquets:   $($Bouquets.Count)"
Write-Host "Plugins:    $($Plugins.Count)"
Write-Host ""
Write-Host "Fertig." -ForegroundColor Green
