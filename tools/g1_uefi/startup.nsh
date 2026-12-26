@echo -off
echo UniXNU G1 probe v4: read only against firmware, logs go under g1 on the boot media only
if exist FS0:\startup.nsh then
  mkdir FS0:\g1
  ver                    > FS0:\g1\00_ver.txt
  alias                  > FS0:\g1\01_alias.txt
  devices                > FS0:\g1\02_devices.txt
  drivers                > FS0:\g1\03_drivers.txt
  dh -p BlockIo          > FS0:\g1\04_dh_blockio.txt
  dh -p DiskIo           > FS0:\g1\05_dh_diskio.txt
  dh -p SimpleFileSystem > FS0:\g1\06_dh_fs.txt
  dh -p DevicePath       > FS0:\g1\07_dh_devicepath.txt
  map                    > FS0:\g1\08_map.txt
  map -r                 > FS0:\g1\09_map_r.txt
  devtree                > FS0:\g1\10_devtree.txt
  memmap                 > FS0:\g1\11_memmap.txt
  echo G1 wrote logs to FS0:\g1
endif
if exist FS1:\startup.nsh then
  mkdir FS1:\g1
  ver                    > FS1:\g1\00_ver.txt
  alias                  > FS1:\g1\01_alias.txt
  devices                > FS1:\g1\02_devices.txt
  drivers                > FS1:\g1\03_drivers.txt
  dh -p BlockIo          > FS1:\g1\04_dh_blockio.txt
  dh -p DiskIo           > FS1:\g1\05_dh_diskio.txt
  dh -p SimpleFileSystem > FS1:\g1\06_dh_fs.txt
  dh -p DevicePath       > FS1:\g1\07_dh_devicepath.txt
  map                    > FS1:\g1\08_map.txt
  map -r                 > FS1:\g1\09_map_r.txt
  devtree                > FS1:\g1\10_devtree.txt
  memmap                 > FS1:\g1\11_memmap.txt
  echo G1 wrote logs to FS1:\g1
endif
if exist FS2:\startup.nsh then
  mkdir FS2:\g1
  ver                    > FS2:\g1\00_ver.txt
  alias                  > FS2:\g1\01_alias.txt
  devices                > FS2:\g1\02_devices.txt
  drivers                > FS2:\g1\03_drivers.txt
  dh -p BlockIo          > FS2:\g1\04_dh_blockio.txt
  dh -p DiskIo           > FS2:\g1\05_dh_diskio.txt
  dh -p SimpleFileSystem > FS2:\g1\06_dh_fs.txt
  dh -p DevicePath       > FS2:\g1\07_dh_devicepath.txt
  map                    > FS2:\g1\08_map.txt
  map -r                 > FS2:\g1\09_map_r.txt
  devtree                > FS2:\g1\10_devtree.txt
  memmap                 > FS2:\g1\11_memmap.txt
  echo G1 wrote logs to FS2:\g1
endif
if exist FS3:\startup.nsh then
  mkdir FS3:\g1
  ver                    > FS3:\g1\00_ver.txt
  alias                  > FS3:\g1\01_alias.txt
  devices                > FS3:\g1\02_devices.txt
  drivers                > FS3:\g1\03_drivers.txt
  dh -p BlockIo          > FS3:\g1\04_dh_blockio.txt
  dh -p DiskIo           > FS3:\g1\05_dh_diskio.txt
  dh -p SimpleFileSystem > FS3:\g1\06_dh_fs.txt
  dh -p DevicePath       > FS3:\g1\07_dh_devicepath.txt
  map                    > FS3:\g1\08_map.txt
  map -r                 > FS3:\g1\09_map_r.txt
  devtree                > FS3:\g1\10_devtree.txt
  memmap                 > FS3:\g1\11_memmap.txt
  echo G1 wrote logs to FS3:\g1
endif
echo G1 finished. If a "G1 wrote logs" line appeared above, power off and bring the g1 folder back.
echo If none appeared, type map at the prompt and send me the FS letters.
