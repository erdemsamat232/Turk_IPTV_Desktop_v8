Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

[System.Windows.Forms.Application]::EnableVisualStyles()

# Window Setup
$form = New-Object System.Windows.Forms.Form
$form.Text = "Türk IPTV Desktop v8 - Kurulum Sihirbazı"
$form.Size = New-Object System.Drawing.Size(620, 420)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#0f0f15")
$form.ForeColor = [System.Drawing.Color]::White

# Header Frame
$header = New-Object System.Windows.Forms.Panel
$header.Size = New-Object System.Drawing.Size(620, 70)
$header.Dock = "Top"
$header.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#181824")
$form.Controls.Add($header)

$lblTitle = New-Object System.Windows.Forms.Label
$lblTitle.Text = "📺 Türk IPTV Desktop v8 Kurulumu"
$lblTitle.Font = New-Object System.Drawing.Font("Segoe UI", 15, [System.Drawing.FontStyle]::Bold)
$lblTitle.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#a855f7")
$lblTitle.Location = New-Object System.Drawing.Point(20, 12)
$lblTitle.AutoSize = $true
$header.Controls.Add($lblTitle)

$lblSub = New-Object System.Windows.Forms.Label
$lblSub.Text = "Yüksek performanslı masaüstü IPTV oynatıcısı"
$lblSub.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$lblSub.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#9a9ab0")
$lblSub.Location = New-Object System.Drawing.Point(22, 42)
$lblSub.AutoSize = $true
$header.Controls.Add($lblSub)

# Body Labels
$lblDesc = New-Object System.Windows.Forms.Label
$lblDesc.Text = "Uygulamanın kurulacağı hedef dizini veya sürücüyü seçin:"
$lblDesc.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$lblDesc.Location = New-Object System.Drawing.Point(25, 90)
$lblDesc.AutoSize = $true
$form.Controls.Add($lblDesc)

# Path Input Box
$txtPath = New-Object System.Windows.Forms.TextBox
$defaultPath = Join-Path $env:LOCALAPPDATA "Programs\TurkIPTVDesktop"
$txtPath.Text = $defaultPath
$txtPath.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$txtPath.Location = New-Object System.Drawing.Point(25, 120)
$txtPath.Size = New-Object System.Drawing.Size(430, 30)
$txtPath.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#181824")
$txtPath.ForeColor = [System.Drawing.Color]::White
$form.Controls.Add($txtPath)

# Browse Button
$btnBrowse = New-Object System.Windows.Forms.Button
$btnBrowse.Text = "Gözat..."
$btnBrowse.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$btnBrowse.Location = New-Object System.Drawing.Point(465, 118)
$btnBrowse.Size = New-Object System.Drawing.Size(100, 30)
$btnBrowse.FlatStyle = "Flat"
$btnBrowse.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#2a2a3d")
$btnBrowse.ForeColor = [System.Drawing.Color]::White
$btnBrowse.Add_Click({
    $folderDlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $folderDlg.SelectedPath = $txtPath.Text
    if ($folderDlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        $txtPath.Text = $folderDlg.SelectedPath
    }
})
$form.Controls.Add($btnBrowse)

# Checkbox Desktop Shortcut
$chkDesktop = New-Object System.Windows.Forms.CheckBox
$chkDesktop.Text = "Masaüstüne kısayol simgesi ekle"
$chkDesktop.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$chkDesktop.Checked = $true
$chkDesktop.Location = New-Object System.Drawing.Point(25, 170)
$chkDesktop.AutoSize = $true
$form.Controls.Add($chkDesktop)

# Checkbox Auto Start
$chkAuto = New-Object System.Windows.Forms.CheckBox
$chkAuto.Text = "Kurulum tamamlanınca uygulamayı otomatik başlat"
$chkAuto.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$chkAuto.Checked = $true
$chkAuto.Location = New-Object System.Drawing.Point(25, 200)
$chkAuto.AutoSize = $true
$form.Controls.Add($chkAuto)

# Status Label
$lblStatus = New-Object System.Windows.Forms.Label
$lblStatus.Text = "Kuruluma başlamak için 'Kur' butonuna basın."
$lblStatus.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$lblStatus.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#9a9ab0")
$lblStatus.Location = New-Object System.Drawing.Point(25, 245)
$lblStatus.AutoSize = $true
$form.Controls.Add($lblStatus)

# Footer Panel & Buttons
$footer = New-Object System.Windows.Forms.Panel
$footer.Size = New-Object System.Drawing.Size(620, 60)
$footer.Dock = "Bottom"
$footer.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#181824")
$form.Controls.Add($footer)

$btnInstall = New-Object System.Windows.Forms.Button
$btnInstall.Text = "Kur ➔"
$btnInstall.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
$btnInstall.Location = New-Object System.Drawing.Point(465, 12)
$btnInstall.Size = New-Object System.Drawing.Size(110, 35)
$btnInstall.FlatStyle = "Flat"
$btnInstall.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#a855f7")
$btnInstall.ForeColor = [System.Drawing.Color]::White
$btnInstall.Add_Click({
    $dest = $txtPath.Text
    $lblStatus.Text = "Dosyalar kopyalanıyor, lütfen bekleyin..."
    $lblStatus.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#a855f7")
    $form.Refresh()
    
    $src = "C:\Users\ERDEM EV\Desktop\update\Turk_IPTV_Desktop_v8\TurkIPTV_Desktop_Tasinabilir"
    
    Stop-Process -Name "TurkIPTV_Desktop", "ffmpeg" -Force -ErrorAction SilentlyContinue
    
    if (-not (Test-Path $dest)) { New-Item -ItemType Directory -Force -Path $dest }
    Copy-Item -Path "$src\*" -Destination $dest -Recurse -Force
    
    # Desktop Shortcut
    if ($chkDesktop.Checked) {
        $shortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "Türk IPTV Desktop.lnk"
        $targetBat = Join-Path $dest "Baslat.bat"
        $WshShell = New-Object -ComObject WScript.Shell
        $Shortcut = $WshShell.CreateShortcut($shortcutPath)
        $Shortcut.TargetPath = $targetBat
        $Shortcut.WorkingDirectory = $dest
        $Shortcut.Save()
    }
    
    # Clear Cache
    Remove-Item -Path "$env:APPDATA\TurkIPDesktop\library.json" -ErrorAction SilentlyContinue
    
    $lblStatus.Text = "Kurulum tamamlandı!"
    [System.Windows.Forms.MessageBox]::Show("Türk IPTV Desktop v8 başarıyla kuruldu!

Kurulum Konumu: $dest", "Başarılı", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information)
    
    if ($chkAuto.Checked) {
        Start-Process (Join-Path $dest "Baslat.bat")
    }
    $form.Close()
})
$footer.Controls.Add($btnInstall)

$btnCancel = New-Object System.Windows.Forms.Button
$btnCancel.Text = "İptal"
$btnCancel.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$btnCancel.Location = New-Object System.Drawing.Point(345, 12)
$btnCancel.Size = New-Object System.Drawing.Size(100, 35)
$btnCancel.FlatStyle = "Flat"
$btnCancel.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#2a2a3d")
$btnCancel.ForeColor = [System.Drawing.Color]::White
$btnCancel.Add_Click({ $form.Close() })
$footer.Controls.Add($btnCancel)

$form.ShowDialog()
