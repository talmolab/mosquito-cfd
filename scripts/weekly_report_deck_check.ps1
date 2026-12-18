# Read a weekly-report deck back through PowerPoint and export its slides
# (OpenSpec add-weekly-report-command, House Style Deck: "The check script").
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File weekly_report_deck_check.ps1 `
#       -Deck <deck.pptx> -Out <observed.json> -Preview <folder>
#
# Writes one JSON object per slide to -Out (UTF-8, no BOM):
#   {"index", "title", "hyperlinks", "pictures", "notes", "fonts", "builds", "texts"}
# where "title" is the text of the shape named "claim" (the helper names it), hyperlinks are
# listed by shape in z-order and, within a shape, in text order, and "fonts" are the distinct
# font names of the slide's text runs, sorted. "builds" lists the slide's
# TimeLine.MainSequence effects in order as {"shape", "click", "entrance", "effect", "duration"}:
# the effect's shape name, whether it is triggered on page click (1), whether it is not an exit,
# its EffectType (msoAnimEffectFade is 10) and its duration in seconds. "texts" lists, in
# z-order, {"name", "text"} for each shape with a text frame whose name is one the helper gives
# a plan line or the link line: key, scope, equation, links, panel-<k>, term-<k>, also-<k> or
# next-<k>; and for the shapes named byline and footer, only their page and date fields: the
# byline's last '|' field, and the footer's first and last fields joined by ' | ' (the other
# fields hold the presenter's name, which the read-back must not). Exports slide-<n>.png at
# 1920 x 1080 into
# -Preview (created if needed; old slide-*.png removed first).
#
# Exit codes: 0 ok; 1 any error (one line on stderr); 2 PowerPoint is not available.
# It never closes a presentation it did not open, and quits PowerPoint only when it started it
# and nothing else is open. ASCII only, Windows PowerShell 5.1 syntax only.

param(
    [Parameter(Mandatory = $true)][string]$Deck,
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Preview
)

$ErrorActionPreference = 'Stop'

if ($null -eq [Type]::GetTypeFromProgID('PowerPoint.Application')) {
    [Console]::Error.WriteLine('PowerPoint is not available')
    exit 2
}

$app = $null
$pres = $null
$wasRunning = $null -ne (Get-Process POWERPNT -ErrorAction SilentlyContinue)
$exitCode = 0
$openBefore = 0
try {
    $app = New-Object -ComObject PowerPoint.Application
    $openBefore = $app.Presentations.Count
    # read-only, untitled, no window
    $pres = $app.Presentations.Open($Deck, -1, 0, 0)

    if (-not (Test-Path -LiteralPath $Preview)) {
        New-Item -ItemType Directory -Force -Path $Preview | Out-Null
    }
    Get-ChildItem -LiteralPath $Preview -Filter 'slide-*.png' | Remove-Item -Force

    $slides = @()
    for ($i = 1; $i -le $pres.Slides.Count; $i++) {
        $slide = $pres.Slides.Item($i)
        $title = ''
        $links = @()
        $pictures = 0
        $fonts = @{}
        $texts = @()
        $shapes = @($slide.Shapes | Sort-Object -Property ZOrderPosition)
        foreach ($shape in $shapes) {
            # 13 = msoPicture
            if ($shape.Type -eq 13) { $pictures++ }
            if ($shape.Name -eq 'claim' -and $shape.HasTextFrame) {
                $title = [string]$shape.TextFrame.TextRange.Text
            }
            if ($shape.HasTextFrame -and
                $shape.Name -match '^(key|scope|equation|links|(panel|term|also|next)-[0-9]+)$') {
                $texts += [pscustomobject]@{
                    name = [string]$shape.Name
                    text = [string]$shape.TextFrame.TextRange.Text
                }
            }
            elseif ($shape.HasTextFrame -and $shape.Name -match '^(byline|footer)$') {
                $fields = @(([string]$shape.TextFrame.TextRange.Text -split '\|') |
                    ForEach-Object { $_.Trim() })
                $kept = $fields[$fields.Count - 1]
                if ($shape.Name -eq 'footer') { $kept = $fields[0] + ' | ' + $kept }
                $texts += [pscustomobject]@{
                    name = [string]$shape.Name
                    text = $kept
                }
            }
            if ($shape.HasTextFrame -and $shape.TextFrame.HasText) {
                $range = $shape.TextFrame.TextRange
                foreach ($run in $range.Runs()) {
                    $fonts[[string]$run.Font.Name] = $true
                    $address = $run.ActionSettings.Item(1).Hyperlink.Address
                    if ($address) { $links += [string]$address }
                }
            }
        }
        $builds = @()
        $sequence = $slide.TimeLine.MainSequence
        for ($e = 1; $e -le $sequence.Count; $e++) {
            $effect = $sequence.Item($e)
            $builds += [pscustomobject]@{
                shape    = [string]$effect.Shape.Name
                click    = ($effect.Timing.TriggerType -eq 1)
                entrance = ($effect.Exit -eq 0)
                effect   = [int]$effect.EffectType
                duration = [double]$effect.Timing.Duration
            }
        }
        $notes = ''
        $placeholders = $slide.NotesPage.Shapes.Placeholders
        for ($p = 1; $p -le $placeholders.Count; $p++) {
            $placeholder = $placeholders.Item($p)
            # 2 = ppPlaceholderBody
            if ($placeholder.PlaceholderFormat.Type -eq 2) {
                $notes = [string]$placeholder.TextFrame.TextRange.Text
            }
        }
        $slides += [pscustomobject]@{
            index      = $i
            title      = $title
            hyperlinks = @($links)
            pictures   = $pictures
            notes      = $notes
            fonts      = @($fonts.Keys | Sort-Object)
            builds     = @($builds)
            texts      = @($texts)
        }
        $png = Join-Path $Preview ('slide-' + $i + '.png')
        $slide.Export($png, 'PNG', 1920, 1080)
    }
    $json = ConvertTo-Json -Depth 10 -InputObject @($slides)
    [IO.File]::WriteAllText($Out, $json, [Text.UTF8Encoding]::new($false))
}
catch {
    [Console]::Error.WriteLine(($_.Exception.Message -replace '\s+', ' ').Trim())
    $exitCode = 1
}
finally {
    if ($null -ne $pres) {
        try { $pres.Close() } catch { }
    }
    if ($null -ne $app) {
        $openAfter = $app.Presentations.Count
        if (-not $wasRunning -and $openAfter -eq 0) {
            try { $app.Quit() } catch { }
        }
        if ($openAfter -lt $openBefore) {
            [Console]::Error.WriteLine('a presentation that was open before the check is closed')
            $exitCode = 1
        }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
    }
}
exit $exitCode
