$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Ufuq Telegram Manager - API setup'
$form.StartPosition = 'CenterScreen'
$form.ClientSize = New-Object System.Drawing.Size(530,280)
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.TopMost = $true
$form.Font = New-Object System.Drawing.Font('Segoe UI',10)
function Add-Label($value,$x,$y,$w,$h) {
    $l=New-Object System.Windows.Forms.Label
    $l.Text=$value
    $l.SetBounds($x,$y,$w,$h)
    $form.Controls.Add($l)
}
Add-Label 'Copy your API credentials from my.telegram.org.' 20 15 490 28
Add-Label 'API ID (numbers only)' 20 50 490 24
$id=New-Object System.Windows.Forms.TextBox
$id.SetBounds(20,76,490,30)
$form.Controls.Add($id)
Add-Label 'API Hash (32 hexadecimal characters)' 20 111 490 24
$hash=New-Object System.Windows.Forms.TextBox
$hash.SetBounds(20,137,490,30)
$hash.UseSystemPasswordChar=$true
$form.Controls.Add($hash)
$show=New-Object System.Windows.Forms.CheckBox
$show.Text='Show hash temporarily'
$show.SetBounds(20,174,230,25)
$show.Add_CheckedChanged({$hash.UseSystemPasswordChar=-not $show.Checked})
$form.Controls.Add($show)
$count=New-Object System.Windows.Forms.Label
$count.SetBounds(260,175,250,24)
$count.Text='Length: 0 / 32'
$hash.Add_TextChanged({$count.Text="Length: $($hash.Text.Trim().Length) / 32"})
$form.Controls.Add($count)
$ok=New-Object System.Windows.Forms.Button
$ok.Text='Continue'
$ok.SetBounds(290,225,110,34)
$ok.Add_Click({
    $number=0
    if (-not [int]::TryParse($id.Text.Trim(),[ref]$number) -or $number -le 0 -or $hash.Text.Trim() -notmatch '^[0-9a-fA-F]{32}$') {
        [void][System.Windows.Forms.MessageBox]::Show('Enter a numeric API ID and exactly 32 hexadecimal characters for the API Hash.','Check input')
        return
    }
    $form.DialogResult=[System.Windows.Forms.DialogResult]::OK
    $form.Close()
})
$form.Controls.Add($ok)
$cancel=New-Object System.Windows.Forms.Button
$cancel.Text='Cancel'
$cancel.SetBounds(410,225,100,34)
$cancel.DialogResult=[System.Windows.Forms.DialogResult]::Cancel
$form.Controls.Add($cancel)
$form.AcceptButton=$ok
$form.CancelButton=$cancel
if ($form.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { $form.Dispose(); exit 2 }
$result=@{api_id=[int]$id.Text.Trim();api_hash=$hash.Text.Trim()}
# stdout goes only to the calling local Python process.
$result | ConvertTo-Json -Compress
$form.Dispose()
