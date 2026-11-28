#ifndef PUI_LINUX_GPIO_H
#define PUI_LINUX_GPIO_H

/* Output GPIO through /sys/class/gpio (works without root on most RPi setups),
   shared by the panel drivers.

   Pins are given as SoC line numbers (BCM numbers on a Raspberry Pi). Since
   kernel 6.6 the Pi's sysfs numbers start at the gpiochip base (512, or 571
   on a Pi 5) rather than 0, so the base of the first "pinctrl-*" chip is
   added; a pin at or above that base is taken as a sysfs number already. */

#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int read_sysfs_line(const char *path, char *buf, size_t len)
{
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = read(fd, buf, len - 1);
    close(fd);
    if (n < 0) return -1;
    buf[n] = '\0';
    buf[strcspn(buf, "\n")] = '\0';
    return 0;
}

static int gpio_base(void)
{
    static int base = -1;
    if (base >= 0) return base;
    base = 0;
    DIR *dir = opendir("/sys/class/gpio");
    if (!dir) return base;
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (strncmp(ent->d_name, "gpiochip", 8) != 0) continue;
        char path[300], label[64], num[16];
        snprintf(path, sizeof(path), "/sys/class/gpio/%s/label", ent->d_name);
        if (read_sysfs_line(path, label, sizeof(label)) < 0) continue;
        if (strncmp(label, "pinctrl-", 8) != 0) continue;
        snprintf(path, sizeof(path), "/sys/class/gpio/%s/base", ent->d_name);
        if (read_sysfs_line(path, num, sizeof(num)) < 0) continue;
        base = atoi(num);
        break;
    }
    closedir(dir);
    return base;
}

static int gpio_sysfs(int pin)
{
    int base = gpio_base();
    return pin < base ? pin + base : pin;
}

static int gpio_export(int pin)
{
    char buf[64];
    pin = gpio_sysfs(pin);
    int fd = open("/sys/class/gpio/export", O_WRONLY);
    if (fd < 0) return -1;
    int n = snprintf(buf, sizeof(buf), "%d", pin);
    if (write(fd, buf, n) < 0) { /* already exported */ }
    close(fd);
    snprintf(buf, sizeof(buf), "/sys/class/gpio/gpio%d/direction", pin);
    fd = open(buf, O_WRONLY);
    if (fd < 0) return -1;
    if (write(fd, "out", 3) < 0) { close(fd); return -1; }
    close(fd);
    return 0;
}

static void gpio_set(int pin, int value)
{
    char buf[64];
    snprintf(buf, sizeof(buf), "/sys/class/gpio/gpio%d/value", gpio_sysfs(pin));
    int fd = open(buf, O_WRONLY);
    if (fd < 0) return;
    if (write(fd, value ? "1" : "0", 1) < 0) { /* nothing to do */ }
    close(fd);
}

/* Pulse an active-low reset line. */
static void gpio_reset(int pin)
{
    if (pin < 0) return;
    gpio_export(pin);
    gpio_set(pin, 0); usleep(100000);
    gpio_set(pin, 1); usleep(100000);
}

#endif /* PUI_LINUX_GPIO_H */
