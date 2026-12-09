# set_pagefile.ps1 - switch C: to a system-managed paging file.
# Run elevated (the chain bat launcher is not admin). Logs to
# G:\hyperporn\pipeline\qc\pagefile_set.log so the outcome is visible
# even though the elevated window closes instantly.
# 2026-12-07: user approved; needed because the box ran out of commit
# space (ESRGAN seg AV + invisible s01 crash on 12-06/07).
$log = 'G:\hyperporn\pipeline\qc\pagefile_set.log'
try {
    # The registry value IS the switch: '?:\pagefile.sys' = system-managed.
    # (Win32_ComputerSystem then reports AutomaticManagedPagefile=True;
    # do NOT try CimInstance.Put() here - that's the WMI API, not CIM.)
    Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management' `
        -Name PagingFiles -Value '?:\pagefile.sys'
    $after = (Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile
    $pf = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management').PagingFiles
    "OK $(Get-Date -Format s) AutomaticManagedPagefile=$after PagingFiles=$pf" |
        Out-File -FilePath $log -Append
} catch {
    "FAIL $(Get-Date -Format s) $($_.Exception.Message)" |
        Out-File -FilePath $log -Append
}
