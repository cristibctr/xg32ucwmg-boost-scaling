# Force the XG32UCWMG to re-run its mode setup (ModeSel) without a power cycle:
# switch DISPLAY2 temporarily to 1920x1080@240 (not saved), wait, then return to the saved mode (480 Hz).
# Usage: powershell -File modebounce.ps1 [hz=240] [seconds=4]
param([int]$Hz = 240, [int]$Wait = 4)
$src = @'
using System; using System.Runtime.InteropServices;
public class DMB {
 [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
 public struct DEVMODE { [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmDeviceName; public short dmSpecVersion, dmDriverVersion, dmSize, dmDriverExtra; public int dmFields, dmPositionX, dmPositionY, dmDisplayOrientation, dmDisplayFixedOutput; public short dmColor, dmDuplex, dmYResolution, dmTTOption, dmCollate; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmFormName; public short dmLogPixels; public int dmBitsPerPel, dmPelsWidth, dmPelsHeight, dmDisplayFlags, dmDisplayFrequency, dmICMMethod, dmICMIntent, dmMediaType, dmDitherType, dmReserved1, dmReserved2, dmPanningWidth, dmPanningHeight; }
 [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
 public struct DISPLAY_DEVICE { public int cb; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string DeviceName; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceString; public int StateFlags; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceID; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceKey; }
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool EnumDisplayDevices(string dev, int i, ref DISPLAY_DEVICE dd, int flags);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool EnumDisplaySettings(string dev, int mode, ref DEVMODE dm);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int ChangeDisplaySettingsEx(string dev, ref DEVMODE dm, IntPtr h, int flags, IntPtr l);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int ChangeDisplaySettingsEx(string dev, IntPtr dm, IntPtr h, int flags, IntPtr l);
 public static string Find() {
  for (int i = 0; i < 10; i++) {
   var dd = new DISPLAY_DEVICE(); dd.cb = Marshal.SizeOf(dd);
   if (!EnumDisplayDevices(null, i, ref dd, 0)) break;
   var mon = new DISPLAY_DEVICE(); mon.cb = dd.cb; EnumDisplayDevices(dd.DeviceName, 0, ref mon, 0);
   if (mon.DeviceID != null && mon.DeviceID.Contains("AUSAA07")) return dd.DeviceName;
  }
  return null;
 }
 public static int SetHz(string dev, int hz) {
  var m = new DEVMODE(); m.dmSize = (short)Marshal.SizeOf(m); EnumDisplaySettings(dev, -1, ref m);
  m.dmDisplayFrequency = hz; m.dmFields = 0x400000; // DM_DISPLAYFREQUENCY
  return ChangeDisplaySettingsEx(dev, ref m, IntPtr.Zero, 0, IntPtr.Zero);
 }
 public static int Restore(string dev) { return ChangeDisplaySettingsEx(dev, IntPtr.Zero, IntPtr.Zero, 0, IntPtr.Zero); }
}
'@
Add-Type $src
$dev = [DMB]::Find()
if (-not $dev) { Write-Output "XG32UCWMG not found"; exit 1 }
Write-Output "$dev -> $Hz Hz: $([DMB]::SetHz($dev, $Hz))"
Start-Sleep -Seconds $Wait
Write-Output "$dev -> saved mode: $([DMB]::Restore($dev))"
