#ifndef PUI_LINUX_GPIO_H
#define PUI_LINUX_GPIO_H

/* Output GPIO through /sys/class/gpio (works without root on most RPi setups),
   shared by the panel drivers. */

#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>

static int gpio_export(int pin)
{
    char buf[64];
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
    snprintf(buf, sizeof(buf), "/sys/class/gpio/gpio%d/value", pin);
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
