---
title: "Windows: Label Volumes by Physical Drive"
date: 2027-01-02
draft: false
description: "Show which physical drive each Windows volume sits on by adding the drive model to the volume label with PowerShell."
categories: ["Windows"]
tags: ["powershell", "storage", "windows"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: "/images/posts/pexels-pixabay-159304.jpg"
socialShare: true
---

Something I use for most of my systems that I find very useful, this is especially true when using multiple drives.  

Adding the drive model to the volume label shows which physical drive is behind each letter in File Explorer. The label is stored on the volume, so it survives reboots.

Run everything in an elevated PowerShell session.

## Map Volumes to Drives

```powershell
Get-Partition | Where-Object DriveLetter | ForEach-Object {
    $d = $_ | Get-Disk
    [pscustomobject]@{
        Drive = "$($_.DriveLetter):"
        Label = ($_ | Get-Volume).FileSystemLabel
        Disk  = $d.Number
        Model = $d.FriendlyName
    }
} | Sort-Object Disk, Drive | Format-Table -AutoSize
```

Use the model in the label, not the disk number, because [disk numbers can change between startups](https://support.microsoft.com/kb/937251/). Dynamic disks are not listed, as [`Get-Disk` does not return them](https://learn.microsoft.com/powershell/module/storage/).

## Set the Labels

Edit the drive letters and names to suit. [NTFS labels can be up to 32 characters, FAT labels up to 11](https://technet.microsoft.com/en-au/library/bb490925.aspx).

```powershell
$labels = [ordered]@{
    'C:' = 'Windows - 990 PRO 1TB'
    'D:' = 'Data - BX500 1TB'
}

foreach ($dl in $labels.Keys) {
    Get-CimInstance Win32_Volume -Filter "DriveLetter = '$dl'" |
        Set-CimInstance -Property @{ Label = $labels[$dl] }
}
```

Before changing a label, check that no script or backup job relies on the old one.

## Verify

```powershell
Get-CimInstance Win32_Volume | Where-Object DriveLetter |
    Sort-Object DriveLetter | Format-Table DriveLetter, Label, FileSystem -AutoSize
```

Press F5 if Explorer still shows the old name. To undo, run the same command with the original label.

## Why Not Set-Volume?

[`Set-Volume -NewFileSystemLabel`](https://learn.microsoft.com/powershell/module/storage/set-volume) is the documented cmdlet for this, but on the test system (PowerShell 7.7.1) it returned `Invalid Parameter` for every volume. The same labels worked through `Win32_Volume`, so the label text was not the problem. The root cause was not identified.

## References

- [Microsoft Support: Disk numbers may change between startups](https://support.microsoft.com/kb/937251/)
- [Microsoft: Label command](https://technet.microsoft.com/en-au/library/bb490925.aspx)
- [Microsoft PowerShell Community: Changing Drive Letters and Labels](https://devblogs.microsoft.com/powershell-community/changing-drive-letters-and-labels-via-powershell/)
- [Microsoft Learn: Set-Volume](https://learn.microsoft.com/powershell/module/storage/set-volume)
- [Microsoft Learn: Storage module](https://learn.microsoft.com/powershell/module/storage/)