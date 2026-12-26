@echo -off
echo S2B relay probe v6 (shell-launched staging app)
if exist FS0:\S2B\S2BSTAGE.EFI then
  FS0:\S2B\S2BSTAGE.EFI
endif
if exist FS1:\S2B\S2BSTAGE.EFI then
  FS1:\S2B\S2BSTAGE.EFI
endif
if exist FS2:\S2B\S2BSTAGE.EFI then
  FS2:\S2B\S2BSTAGE.EFI
endif
if exist FS3:\S2B\S2BSTAGE.EFI then
  FS3:\S2B\S2BSTAGE.EFI
endif
echo S2B relay: app not found or it returned; power off and report this screen.
