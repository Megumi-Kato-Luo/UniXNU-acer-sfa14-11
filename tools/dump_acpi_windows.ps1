# Dump every ACPI firmware table on Windows through kernel32.
# Read-only against firmware data; the only writes are the .bin files under -OutDir.
# Requires an elevated PowerShell (SeSystemEnvironmentPrivilege). Without elevation
# the size query returns 0 and GetLastError is 5 (Access is denied); the script
# prints that instead of guessing.
# Endianness note (learned from a failed run, GetLastError=1 ERROR_INVALID_FUNCTION):
# the provider signature is a big-endian packed constant ('ACPI' = 0x41435049, like
# the well-known 'RSMB' = 0x52534D42), while a table ID is little-endian, i.e. the
# Microsoft documentation's "reverse the characters" rule. Getting the provider
# wrong fails with error 1, not error 5.
#
# Why not WMI: `Win32_ACPITable` does not exist on this machine (HRESULT 0x80041010),
# see docs/NEGATIVE_RESULTS.md entry 15.
# Why the C# source is one single-quoted line: a here-string pasted into the console
# leaves PowerShell sitting at the `>>` continuation prompt, so the paste looks like
# it never runs. This form pastes as ordinary statements.
# Known limit: for tables sharing one name (several SSDTs) GetSystemFirmwareTable
# returns only the first.
# DSDT note (2026-12-25 run): the enumeration on this machine listed 15 signatures
# without DSDT. Spec-level reason (inference, not yet behavioural proof): the XSDT
# points at every table except DSDT/FACS; DSDT is referenced by the FACP pointer
# instead. The script now always adds DSDT to the fetch list — a saved DSDT.bin
# closes the question, a SIZE0/READ0 line records the error code either way.

param([string] $OutDir = "$env:PUBLIC\unixnu_acpi")

$src = 'using System;using System.Collections.Generic;using System.IO;using System.Runtime.InteropServices;using System.Text;public static class Fw{[DllImport("kernel32.dll",SetLastError=true)]static extern uint EnumSystemFirmwareTables(uint p,IntPtr b,uint n);[DllImport("kernel32.dll",SetLastError=true)]static extern uint GetSystemFirmwareTable(uint p,uint id,IntPtr b,uint n);static uint Le(string t){return (uint)(t[0]|(t[1]<<8)|(t[2]<<16)|(t[3]<<24));}static uint Be(string t){return (uint)((t[0]<<24)|(t[1]<<16)|(t[2]<<8)|t[3]);}static bool Valid(string s){if(s.Length!=4)return false;foreach(char c in s)if(!char.IsLetterOrDigit(c))return false;return true;}public static string Run(string dir){uint p=Be("ACPI");uint need=EnumSystemFirmwareTables(p,IntPtr.Zero,0);if(need==0)return "ENUM_FAILED err="+Marshal.GetLastWin32Error()+" (5 means not elevated)";IntPtr b=Marshal.AllocHGlobal((int)need);EnumSystemFirmwareTables(p,b,need);string text=Marshal.PtrToStringAnsi(b,(int)need);Marshal.FreeHGlobal(b);List<string> names=new List<string>();foreach(string q in text.Split(new char[]{(char)0}))if(Valid(q)&&!names.Contains(q))names.Add(q);if(names.Count==0)for(int i=0;i+4<=text.Length;i+=4){string q=text.Substring(i,4);if(Valid(q)&&!names.Contains(q))names.Add(q);}bool dsdtAdded=false;if(!names.Contains("DSDT")){names.Add("DSDT");dsdtAdded=true;}Directory.CreateDirectory(dir);StringBuilder sb=new StringBuilder();sb.Append("TABLES("+names.Count+"): "+string.Join(" ",names.ToArray())+"\n");if(dsdtAdded)sb.Append("DSDT not enumerated - per ACPI spec XSDT lists every table except DSDT/FACS, which FACP points to; forcing a direct fetch, SIZE0/READ0 would close the question\n");foreach(string name in names){if(name=="MSDM"){sb.Append("MSDM skipped (license credential table; never export or read)\n");continue;}uint id=Le(name);uint sz=GetSystemFirmwareTable(p,id,IntPtr.Zero,0);if(sz==0){sb.Append(name+" SIZE0 err="+Marshal.GetLastWin32Error()+"\n");continue;}IntPtr d=Marshal.AllocHGlobal((int)sz);uint got=GetSystemFirmwareTable(p,id,d,sz);if(got==0){sb.Append(name+" READ0 err="+Marshal.GetLastWin32Error()+"\n");Marshal.FreeHGlobal(d);continue;}byte[] bytes=new byte[(int)got];Marshal.Copy(d,bytes,0,(int)got);Marshal.FreeHGlobal(d);File.WriteAllBytes(Path.Combine(dir,name+".bin"),bytes);sb.Append(name+" = "+got+" bytes\n");}return sb.ToString();}}'

Add-Type -TypeDefinition $src -ErrorAction Stop
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Output ("Elevated=" + $admin)
[Fw]::Run($OutDir)
Get-ChildItem $OutDir -Filter *.bin | ForEach-Object {
  "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
}
