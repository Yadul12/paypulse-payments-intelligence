param(
    [string]$WorkbookPath = "C:\Users\jainy\.gemini\antigravity\scratch\paypulse\excel\PayPulse_Payments_Intelligence.xlsx"
)

$ErrorActionPreference = "Stop"
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
$excel.ScreenUpdating = $false

try {
    $wb = $excel.Workbooks.Open($WorkbookPath)
    $excel.CalculateFullRebuild()
    $wb.Save()

    $errorStrings = @("#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#N/A", "#NUM!", "#NULL!")
    $totalErrors = 0
    $totalFormulas = 0

    foreach ($ws in $wb.Worksheets) {
        $used = $ws.UsedRange
        $vals = $used.Value2
        $forms = $used.Formula
        $sheetErrors = 0
        $sheetFormulas = 0

        if ($vals -is [System.Array]) {
            $rows = $vals.GetLength(0)
            $cols = $vals.GetLength(1)
            for ($r = 1; $r -le $rows; $r++) {
                for ($c = 1; $c -le $cols; $c++) {
                    $f = $forms[$r, $c]
                    if ($f -is [string] -and $f.StartsWith("=")) {
                        $sheetFormulas++
                        $v = $vals[$r, $c]
                        # Excel COM returns negative int CVErr (-2146826281 etc.) for formula errors
                        if ($v -is [int] -and $v -lt -2146820000) {
                            $sheetErrors++
                            if ($sheetErrors -le 5) {
                                Write-Output "  ERROR on $($ws.Name) R${r}C${c}: CVErr=$v | Formula=$f"
                            }
                        } elseif ($v -is [string] -and ($errorStrings -contains $v)) {
                            $sheetErrors++
                            if ($sheetErrors -le 5) {
                                Write-Output "  ERROR on $($ws.Name) R${r}C${c}: Val=$v | Formula=$f"
                            }
                        }
                    }
                }
            }
        }
        $totalFormulas += $sheetFormulas
        $totalErrors += $sheetErrors
        Write-Output ("Sheet {0,-22} | Formulas: {1,6} | Errors: {2}" -f $ws.Name, $sheetFormulas, $sheetErrors)
    }

    # Print key evaluated KPI values from Payment_Dashboard
    $dash = $wb.Worksheets.Item("Payment_Dashboard")
    Write-Output "`n=== Evaluated Payment_Dashboard KPIs ==="
    Write-Output ("  Sample Txns (A5)        : {0}" -f $dash.Range("A5").Value2)
    Write-Output ("  Sample TPV (C5)         : {0:N2}" -f $dash.Range("C5").Value2)
    Write-Output ("  Sample Success Rate (E5): {0:P2}" -f $dash.Range("E5").Value2)
    Write-Output ("  Sample Failure Rate (G5): {0:P2}" -f $dash.Range("G5").Value2)
    Write-Output ("  Sample ATV (I5)         : {0:N2}" -f $dash.Range("I5").Value2)
    Write-Output ("  Processed Refunds (K5)  : {0:N2}" -f $dash.Range("K5").Value2)
    Write-Output ("  Warehouse 150k TPV (M5) : {0:N2}" -f $dash.Range("M5").Value2)
    Write-Output ("  Interactive PM Vol (B10): {0}" -f $dash.Range("B10").Value2)
    Write-Output ("  Interactive Cat Val(H11): {0:N2}" -f $dash.Range("H11").Value2)
    Write-Output "`nTOTAL FORMULAS: $totalFormulas | TOTAL ERRORS: $totalErrors"

    $wb.Close($true)
    if ($totalErrors -gt 0) {
        exit 2
    }
} finally {
    $excel.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($excel) | Out-Null
}
