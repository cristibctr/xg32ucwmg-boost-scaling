# DDC/CI VCP get/set for the XG32UCWMG (dxva2). Usage:
#   pwsh -File ddc.ps1 get 0x87            -> "cur max"
#   pwsh -File ddc.ps1 set 0x87 50
#   pwsh -File ddc.ps1 caps                -> capabilities string
param([string]$Op, [string]$Code = "0", [int]$Value = 0)
$src = @'
using System; using System.Runtime.InteropServices; using System.Text;
public class DDC {
 [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct PHYS { public IntPtr h; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string desc; }
 public delegate bool MonEnum(IntPtr hMon, IntPtr hdc, IntPtr rc, IntPtr d);
 [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct MONINFOEX { public int cb; public int l,t,r,b, wl,wt,wr,wb; public int flags; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dev; }
 [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr rc, MonEnum cb, IntPtr d);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool GetMonitorInfo(IntPtr h, ref MONINFOEX mi);
 [DllImport("dxva2.dll")] static extern bool GetNumberOfPhysicalMonitorsFromHMONITOR(IntPtr h, out uint n);
 [DllImport("dxva2.dll")] static extern bool GetPhysicalMonitorsFromHMONITOR(IntPtr h, uint n, [Out] PHYS[] a);
 [DllImport("dxva2.dll")] public static extern bool GetVCPFeatureAndVCPFeatureReply(IntPtr h, byte code, IntPtr type, out uint cur, out uint max);
 [DllImport("dxva2.dll")] public static extern bool SetVCPFeature(IntPtr h, byte code, uint v);
 [DllImport("dxva2.dll")] public static extern bool GetCapabilitiesStringLength(IntPtr h, out uint len);
 [DllImport("dxva2.dll")] public static extern bool CapabilitiesRequestAndCapabilitiesReply(IntPtr h, StringBuilder s, uint len);
 public static string Seen = ""; public static bool Ok = false; public static IntPtr Find(string devName) {
  IntPtr found = IntPtr.Zero;
  EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (hm, hdc, rc, d) => {
   var mi = new MONINFOEX(); mi.cb = Marshal.SizeOf(mi); GetMonitorInfo(hm, ref mi); Seen += "[" + mi.dev + "]";
   if (mi.dev != null && mi.dev.TrimEnd((char)0) == devName) { uint n; bool r1 = GetNumberOfPhysicalMonitorsFromHMONITOR(hm, out n); var a = new PHYS[n]; bool r2 = n > 0 && GetPhysicalMonitorsFromHMONITOR(hm, n, a); Seen += " n=" + n + " r1=" + r1 + " r2=" + r2 + " err=" + Marshal.GetLastWin32Error(); if (n > 0 && r2) { found = a[0].h; Ok = true; } }
   return true; }, IntPtr.Zero);
  return found;
 }
}
'@
Add-Type $src
$h = [DDC]::Find("\\.\DISPLAY2")
if (-not [DDC]::Ok) { "monitor handle not found; seen " + [DDC]::Seen; exit 1 }
$c = [byte][Convert]::ToInt32($Code, 16)
switch ($Op) {
 "get"  { $cur = 0; $max = 0; if ([DDC]::GetVCPFeatureAndVCPFeatureReply($h, $c, [IntPtr]::Zero, [ref]$cur, [ref]$max)) { "$cur $max" } else { "ERR" } }
 "set"  { if ([DDC]::SetVCPFeature($h, $c, [uint32]$Value)) { "OK" } else { "ERR" } }
 "caps" { $n = 0; [void][DDC]::GetCapabilitiesStringLength($h, [ref]$n); $sb = New-Object Text.StringBuilder ([int]$n); [void][DDC]::CapabilitiesRequestAndCapabilitiesReply($h, $sb, $n); $sb.ToString() }
}
