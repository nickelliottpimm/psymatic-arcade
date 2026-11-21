#!/usr/bin/env python3
"""Full-screen test card for tuning TV underscan (the KMS margins in cmdline.txt).

Each edge has nested coloured frames, 8 px apart, numbered 0, 8, 16, ...
Read off the smallest number you can fully see on each edge. If you can see
the outer white frame (0) on every edge, the margins could be smaller.
Press any key, click, or press a pad button to exit (closes after 60 s anyway).
"""
import time
import pygame

COLS = [(255, 255, 255), (255, 70, 200), (70, 240, 255), (255, 220, 70), (120, 255, 120)]

pygame.init()
s = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
pygame.mouse.set_visible(False)
pygame.joystick.init()
pads = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
W, H = s.get_size()
f = pygame.font.SysFont("dejavusansmono", 14, bold=True)
big = pygame.font.SysFont("dejavusansmono", 28, bold=True)
s.fill((12, 9, 28))
for i in range(10):
    d = i * 8
    pygame.draw.rect(s, COLS[i % len(COLS)], (d, d, W - 2 * d, H - 2 * d), 2)
    lab = f.render(str(d), True, COLS[i % len(COLS)])
    s.blit(lab, (W // 2 - 60 + i * 14, d + 2))        # top
    s.blit(lab, (W // 2 - 60 + i * 14, H - d - 16))   # bottom
    s.blit(lab, (d + 3, H // 2 - 80 + i * 16))        # left
    s.blit(lab, (W - d - 24, H // 2 - 80 + i * 16))   # right
msg = big.render(f"underscan test {W}x{H}", True, (226, 220, 255))
s.blit(msg, msg.get_rect(center=(W // 2, H // 2)))
sub = f.render("smallest fully visible number per edge?  any button exits", True, (116, 104, 160))
s.blit(sub, sub.get_rect(center=(W // 2, H // 2 + 30)))
pygame.display.flip()
end = time.time() + 60
while time.time() < end:
    e = pygame.event.wait(500)
    if e.type in (pygame.QUIT, pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN):
        break
pygame.quit()
