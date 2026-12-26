# Standards and tool versions

| Reference | Application and check |
| --- | --- |
| [OME-Zarr 0.5](https://ngff.openmicroscopy.org/0.5/) | The receipt captures the sender's root image, axis order and dataset order. The project implements a bounded profile. |
| [Zarr v3 core](https://zarr-specs.readthedocs.io/en/latest/v3/core/) and [default chunk key encoding](https://zarr-specs.readthedocs.io/en/latest/v3/chunk-key-encodings/default/index.html) | Read the default keys and regular chunk grid. Exercise both separators and an edge region in tests. |
| [rclone 1.76.1](https://github.com/rclone/rclone/releases/tag/v1.76.1) | Run the pinned Windows x64 comparator. The setup verifies its upstream release archive digest. [MIT notice](Notices/rclone-1.76.1.txt). |
| [Python for Windows](https://docs.python.org/3/using/windows.html) | Use Python 3.11 in the delivered workflow. Python 3.14.11 was installed locally for the newer strict-read comparison. |
| [Zarr 3.1.6](https://pypi.org/project/zarr/3.1.6/) and [Zarr 3.5.0](https://pypi.org/project/zarr/3.5.0/) | Fixture and strict-read dependencies only. Their installed distributions retain metadata and notices. No dependency code from either environment is included in the source ZIP. |
| [ASD-STE100 Issue 9](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf#page=87) | Apply one action per step, short instructions, and consistent terms. Full dictionary audit pending. |

The project source ZIP contains authored source and generated artwork. rclone is downloaded from the upstream release during setup. The rclone install does not change PATH or global configuration.
