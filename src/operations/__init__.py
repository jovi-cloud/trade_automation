"""M4.1 operational reliability helpers.

This package is deliberately outside the collector import closure
(``src.integrations.kite.collector_cli``): the supervisor relaunches the collector from
on-disk code, so nothing here may be imported by the collector or by ``src.monitoring``'s
package initialiser. Keep this initialiser import-free.
"""
