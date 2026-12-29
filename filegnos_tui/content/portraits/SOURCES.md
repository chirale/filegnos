# Library image credits

Filegnos includes 72 adapted images. The [machine-readable source registry](../portrait-sources.json) gives the published title, attribution, source links, license or public-domain basis, earlier edits and Filegnos changes for each image. It also records the original dimensions, byte count and SHA-256 digest. The two sources named `deepseek-original.jpg` belong to different collections and have different digests.

The original files were acquired on 29 December 2026 and are archived separately. The `-original` suffix identifies a downloaded source, which can include a crop, conversion or other edit made before publication. Only its filename changed in the archive. The links below point to the source records and the images they supplied.

## Reuse and attribution

The images retain their own terms alongside the project’s Apache-2.0 license. For CC BY material, preserve the credits, notices, license links and existing modification history, and identify any further changes. The linked licenses include disclaimers of warranties. Credits for CC0 and public-domain works document their origin without imposing a new attribution requirement. A paper’s license covers its credited figures under the terms stated by the publisher. Models and software have their own terms.

These records preserve the supplied credits and declarations. They do not independently establish a chain of rights, grant trademark permissions or provide a model release. The use of a name, photograph or logo does not imply endorsement. Trademark and personality rights remain with their holders.

## Filegnos adaptations

Eight portraits use AI-assisted grayscale pixel art with square crops and ordered dithering. The six earlier portraits also simplify the background. The two newer ones use a newspaper illustration style. The 64 other images are rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. SVGs are rasterized and all 64 images are resized for the terminal with the original aspect ratio preserved.

Each caption’s asterisk opens the image credits. The DwarfStar article shares the Salvatore Sanfilippo portrait and its credits. The entries for Georgi Gerganov, Alex Krizhevsky, Nick Frosst and Alan Turing use diagrams of their work.

## Excluded Alan Turing photographs

The active [Alan Turing entry](#alan-turing) uses a diagram of the imitation game. Filegnos excludes both historical photographs and their adaptations as a precaution.

- **Alan Turing Aged 16**, 1928–29. The passport photograph is held by [King’s College, Cambridge, The Turing Digital Archive, AMT/K/7/4](https://turingarchive.kings.cam.ac.uk/material-given-kings-college-cambridge-1960-amtk/amt-k-7-4). [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Alan_Turing_Aged_16.jpg) cites expired copyright but identifies Arthur Reginald Chaffin (1893–1954) as only a possible photographer. Filegnos leaves the image out while the attribution and rights basis remain uncertain.
- **Alan Turing (1951)**, 29 March 1951, Elliott & Fry studio. [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Alan_Turing_(1951).jpg) records a public-domain rationale for the [Computer History Museum source](https://www.computerhistory.org/timeline/1949/). The [National Portrait Gallery](https://www.npg.org.uk/collections/search/use-this-image/?mkey=mw165875) asserts rights and offers a CC BY-NC-ND license. Filegnos excludes `turing-original.jpg` and its adaptation `turing.png` while these accounts conflict.

## Credits by subject

[Engines](<#engines>) · [Concepts](<#concepts>) · [Models](<#models>) · [People](<#people>) · [Organizations](<#organizations>) · [Tools](<#tools>)

## Engines

### llama.cpp

Wayner Barrios compares llama.cpp with three Apple silicon runtimes.

*Framework capability comparison*

**Wayner Barrios**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2601.19139v2>) · [Original SVG](<https://arxiv.org/html/2601.19139v2/fig5_framework_radar.svg>) · [Paper version and license](<https://arxiv.org/abs/2601.19139v2>)

Figure 1 of “Native LLM and MLLM Inference at Scale on Apple Silicon” compares llama.cpp, mlx-lm, vLLM-metal and vllm-mlx. The ratings are Barrios’s assessment.

`llama-cpp-original.svg` → `llama-cpp.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### MLX LM

A Mac Studio for local MLX LM inference, photographed by Paul Hudson.

*Mac Studio* (2023-08-16)

**Paul Hudson (p_a_h)**

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Paul Hudson on Flickr](<https://www.flickr.com/photos/pahudson/53120670902/>) · [Original JPEG](<https://live.staticflickr.com/65535/53120670902_4fe415944e_b.jpg>) · [Commons license review](<https://commons.wikimedia.org/wiki/File:Back_of_a_Mac_Studio.jpg>)

The rear of a Mac Studio illustrates hardware on which MLX LM can run. The software is not visible. Commons verified Flickr’s CC BY 2.0 license. Trademark rights remain with their holders. Flickr supplied this 1024 × 683 JPEG, already resized by the service.

`mlx-lm-original.jpg` → `mlx-lm.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Ollama

Tang and Zheng compare tool calls across three Ollama configurations.

*Per-seed protocol fidelity under three configurations* (2026-09-22)

**Lijuan Tang, Yuemeng Zheng**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2609.26693v1>) · [Original PNG](<https://arxiv.org/html/2609.26693v1/serving_modes.png>) · [Paper version and license](<https://arxiv.org/abs/2609.26693v1>)

Figure 3 of “Measuring the Serving Stack Instead of the Model: Hidden Confounds in Local Tool-Use Evaluation” compares how often each model’s responses followed the required tool schema. The label “rej” means that Ollama rejected the native request before the model ran. The paper lists no separate figure credit. The source reports no earlier edits.

`ollama-original.png` → `ollama.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### oMLX

Wayner Barrios measures concurrent requests on vllm-mlx.

*Concurrency scaling on vllm-mlx* (2026-01-29)

**Wayner Barrios**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2601.19139v2>) · [Original SVG](<https://arxiv.org/html/2601.19139v2/fig3_concurrency_scaling.svg>) · [Paper version and license](<https://arxiv.org/abs/2601.19139v2>)

Figure 2 of “Native LLM and MLLM Inference at Scale on Apple Silicon” compares token and request throughput for three Qwen3 models. It illustrates how a server handles simultaneous requests, a feature relevant to oMLX. The measurements come from vllm-mlx, a separate application from oMLX. The source lists no separate figure credit. The source reports no earlier edits.

`omlx-original.svg` → `omlx.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### OpenCode

Oussama Ben Sghaier and colleagues chart OpenCode’s release history.

*Cumulative Releases Over Time*

**Oussama Ben Sghaier, Hao Li, Bram Adams, Ahmed E. Hassan**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/abs/2607.03691>) · [Original SVG](<https://arxiv.org/html/2607.03691v2/rq0_cumulative_releases.svg>) · [Paper version and license](<https://arxiv.org/abs/2607.03691v2>)

Figure 4 of “Don’t Blame the Large Language Model: How Agent Harness Evolution Shapes Coding Agent Quality” plots cumulative release counts. The blue curve in the original shows OpenCode’s releases. It ends in February 2026 above the other curves. The counts measure release activity. The SVG comes from the arXiv HTML edition.

`opencode-original.svg` → `opencode.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Splash

A Mac mini M4 that can run Splash, photographed by Seasider53.

*Mac mini 2024 (cropped)*

**Seasider53**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Mac_mini_2024_(cropped).jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/4/47/Mac_mini_2024_%28cropped%29.jpg>) · [Uncropped photograph](<https://commons.wikimedia.org/wiki/File:Mac_mini_2024.jpg>)

The Mac mini M4 is one example of Apple silicon hardware compatible with Splash. The source on Commons is an existing crop of Seasider53’s photograph “Mac mini 2024”.

`splash-original.jpg` → `splash.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Unsloth

Arjun S. Nair compares two Unsloth LoRA setups with Chronicals.

*Fair LoRA Comparison: rank=32, alpha=32, same trainable params (17.6M)*

**Arjun S. Nair**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/abs/2601.02609>) · [Original PNG](<https://arxiv.org/html/2601.02609v1/Figures/Figure_4_lora_comparison.png>) · [Paper version and license](<https://arxiv.org/abs/2601.02609v1>)

Figure 13 of “Chronicals: A High-Performance Framework for LLM Fine-Tuning with 3.51x Speedup over Unsloth” compares training speed and memory use. Nair developed Chronicals. These results apply to the particular test in the paper. The PNG comes from the arXiv HTML edition.

`unsloth-original.png` → `unsloth.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### vLLM

The vLLM scheduler coordinates workers and their KV caches.

*vLLM system overview*

**Woosuk Kwon, Zhuohan Li, Siyuan Zhuang, Ying Sheng, Lianmin Zheng, Cody Hao Yu, Joseph E. Gonzalez, Hao Zhang, Ion Stoica**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/abs/2309.06180>) · [Original PNG](<https://arxiv.org/html/2309.06180v1/system-overview.png>) · [Paper version and license](<https://arxiv.org/abs/2309.06180v1>)

The vLLM authors’ system diagram is Figure 4 of “Efficient Memory Management for Large Language Model Serving with PagedAttention” (2023). The PNG comes from the arXiv HTML edition.

`vllm-original.png` → `vllm.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### whisper.cpp

Lee Ball’s spectrogram of the spoken vowel /i/.

*Spectrogram of close front unrounded vowel (IPA i)*

**Lee Ball (Catleeball)**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Spectrogram_of_close_front_unrounded_vowel_(IPA_i).png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/9/9b/Spectrogram_of_close_front_unrounded_vowel_%28IPA_i%29.png>) · [Source recording on Commons](<https://commons.wikimedia.org/wiki/File:Close_front_unrounded_vowel.ogg>)

Ball used Praat and the Commons recording “Close front unrounded vowel.ogg” to illustrate speech across time and frequency. The log-Mel representation used by whisper.cpp differs from this example.

`whisper-cpp-original.png` → `whisper-cpp.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

## Concepts

### A short AI timeline

Betty Snyder and Glen Beck programming ENIAC, circa 1947–55.

*Glen Beck and Betty Snyder program the ENIAC in building 328 at the Ballistic Research Laboratory* (circa 1947–1955)

**U.S. Army, photographer unidentified**

[Public domain as listed by Wikimedia Commons (U.S. Army work)](<https://commons.wikimedia.org/wiki/File:Glen_Beck_and_Betty_Snyder_program_the_ENIAC_in_building_328_at_the_Ballistic_Research_Laboratory.jpg#Licensing>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Glen_Beck_and_Betty_Snyder_program_the_ENIAC_in_building_328_at_the_Ballistic_Research_Laboratory.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/d/d3/Glen_Beck_and_Betty_Snyder_program_the_ENIAC_in_building_328_at_the_Ballistic_Research_Laboratory.jpg>)

Snyder is in the foreground and Beck in the background. The photograph comes from the U.S. Army’s Ballistic Research Laboratory. Wikimedia Commons identifies it as a U.S. Army work.

`timeline-original.jpg` → `timeline.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Attention

One attention head maps queries and keys into a shared space.

*Creating a joint query-key embedding space for a single attention head*

**Catherine Yeh, Yida Chen, Aoyu Wu, Cynthia Chen, Fernanda Viégas, Martin Wattenberg**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2305.03210v1>) · [Original PNG](<https://arxiv.org/html/2305.03210v1/figs/joint_embedding.png>) · [Paper version and license](<https://arxiv.org/abs/2305.03210v1>)

Figure 1 of “AttentionViz: A Global View of Transformer Attention” follows tokens through their query and key projections. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`attention-original.png` → `attention.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Autoregressive models

A causal mask prevents a decoder from seeing future tokens.

*Decoder self-attention with causal masking, detailed diagram*

**dvgodoy**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Decoder_self-attention_with_causal_masking,_detailed_diagram.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/7/72/Decoder_self-attention_with_causal_masking%2C_detailed_diagram.png>) · [Deep learning illustrations](<https://github.com/dvgodoy/dl-visuals/>)

This diagram of autoregressive generation comes from dvgodoy’s collection of deep learning illustrations, also available on Wikimedia Commons. The source reports no earlier edits.

`autoregressive-models-original.png` → `autoregressive-models.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Checkpoints, weights and model files

How training processes divide model and optimizer state.

*Sharding of checkpoints during training of conventional DNNs and LLMs*

**Avinash Maurya, Robert Underwood, M. Mustafa Rafique, Franck Cappello, Bogdan Nicolae**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2406.10707v1>) · [Original SVG](<https://arxiv.org/html/2406.10707v1/ckpt-sharding.svg>) · [Paper version and license](<https://arxiv.org/abs/2406.10707v1>)

Figure 2 of “DataStates-LLM: Lazy Asynchronous Checkpointing for Large Language Models” compares checkpoint sharding during training of conventional deep neural networks and large language models. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`checkpoints-original.svg` → `checkpoints.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Decoding model variants

Benchmark scores by active parameter count in the Mixtral study.

*Results across model sizes and benchmark categories*

**Albert Q. Jiang, Alexandre Sablayrolles, Antoine Roux, Arthur Mensch, Blanche Savary, Chris Bamford, Devendra Singh Chaplot, Diego de las Casas, Emma Bou Hanna, Florian Bressand, Gianna Lengyel, Guillaume Bour, Guillaume Lample, Lélio Renard Lavaud, Lucile Saulnier, Marie-Anne Lachaux, Pierre Stock, Sandeep Subramanian, Sophia Yang, Szymon Antoniak, Teven Le Scao, Théophile Gervet, Thibaut Lavril, Thomas Wang, Timothée Lacroix, William El Sayed**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2401.04088v1>) · [Original PNG](<https://arxiv.org/html/2401.04088v1/images/231209_scaling.png>) · [Paper version and license](<https://arxiv.org/abs/2401.04088v1>)

Figure 3 of “Mixtral of Experts” compares published models of different sizes across several task categories. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`model-variants-original.png` → `model-variants.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Diffusion models

Forward and reverse steps in a diffusion model.

*State diagram of a variational diffusion model*

**Stanley H. Chan**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2403.18103v1>) · [Original PNG](<https://arxiv.org/html/2403.18103v1/pix/Figure07_variation_diffusion_state_diagram.png>) · [Paper version and license](<https://arxiv.org/abs/2403.18103v1>)

Figure 7 of Stanley H. Chan’s “Tutorial on Diffusion Models for Imaging and Vision” uses opposing arrows to show transitions between states. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`diffusion-models-original.png` → `diffusion-models.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Embeddings

How absolute position is encoded across 100 embedding dimensions.

*Absolute positional encoding*

**Nils Blümer**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Absolute_positional_encoding.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/a/a9/Absolute_positional_encoding.png>)

Nils Blümer illustrates the positional encoding described by Vaswani and colleagues in 2017.

`embeddings-original.png` → `embeddings.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Executables, libraries and scripts

Ange Albertini maps the structure of a 64-bit ELF executable.

*ELF Executable and Linkable Format diagram by Ange Albertini* (2013-12-06)

**Ange Albertini**

[Creative Commons Attribution 1.0 Generic (CC BY 1.0)](<https://creativecommons.org/licenses/by/1.0>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:ELF_Executable_and_Linkable_Format_diagram_by_Ange_Albertini.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/e/e4/ELF_Executable_and_Linkable_Format_diagram_by_Ange_Albertini.png>) · [Albertini’s source SVG](<https://github.com/corkami/pics/blob/28cb0226093ed57b348723bc473cea0162dad366/binary/elf101/elf101-64.svg>)

The original SVG is part of Ange Albertini’s corkami/pics project. The Commons contributor converted the SVG to PNG with ImageMagick before publication.

`executables-original.png` → `executables.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### File and tensor hashes

Small input changes produce very different file digests.

*Cryptographic Hash Function* (2008-11-27)

**Jorge Stolfi, based on a diagram by Helix84**

[Public domain as listed by Wikimedia Commons (released by the creator)](<https://commons.wikimedia.org/wiki/File:Cryptographic_Hash_Function.svg#Licensing>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Cryptographic_Hash_Function.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/2/2b/Cryptographic_Hash_Function.svg>) · [Helix84’s original diagram](<https://commons.wikimedia.org/wiki/File:Hash_function.svg>)

Jorge Stolfi’s diagram illustrates the effect of small changes on SHA-1 digests. Stolfi based this diagram on “Hash function.svg” by Helix84.

`file-hashes-original.svg` → `file-hashes.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### File formats and detection

How a ZIP64 archive arranges its records on disk.

*ZIP-64 Internal Layout* (2009-08-07 (original), 2012-06-11 (vector version))

**Niklaus Aeschbache (original), Charlie Todd (vector version)**

[Public domain as listed by Wikimedia Commons (source and vector version released into the public domain)](<https://commons.wikimedia.org/wiki/File:ZIP-64_Internal_Layout.svg#Licensing>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:ZIP-64_Internal_Layout.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/6/63/ZIP-64_Internal_Layout.svg>)

Wikimedia Commons cites the public-domain statement in Enter AG’s 2009 technical documentation. The SVG credits Charlie Todd with the 2012 vector version of the diagram from Niklaus Aeschbache’s 2009 documentation.

`file-formats-original.svg` → `file-formats.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Fine-tuning and instruction variants

Memory use in full fine-tuning, LoRA and QLoRA.

*Different finetuning methods and their memory requirements*

**Tim Dettmers, Artidoro Pagnoni, Ari Holtzman, Luke Zettlemoyer**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2305.14314v1>) · [Original PNG](<https://arxiv.org/html/2305.14314v1/qlora.png>) · [Paper version and license](<https://arxiv.org/abs/2305.14314v1>)

Figure 1 of “QLoRA: Efficient Finetuning of Quantized LLMs” compares updating every weight with training adapters using LoRA or QLoRA. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`fine-tuning-original.png` → `fine-tuning.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### GGUF

Ando and colleagues trace a dot product with GGUF’s Q6_K weights.

*Dataflow for the Q6_K dot-product operation*

**Takuto Ando, Yu Eto, Ayumu Takeuchi, Yasuhiko Nakashima**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2512.00335v1>) · [Original SVG](<https://arxiv.org/html/2512.00335v1/q6kdot.svg>) · [Paper version and license](<https://arxiv.org/abs/2512.00335v1>)

Figure 8 of “Efficient Kernel Mapping and Comprehensive System Evaluation of LLM Acceleration on a CGLA” shows how a dot product uses weights in the Q6_K quantization format found in GGUF files.

`gguf-original.svg` → `gguf.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Inference and training

A neural network tells a starfish from a sea urchin.

*Simplified neural network example*

**Mikael Häggström, M.D.**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Simplified_neural_network_example.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/b/b7/Simplified_neural_network_example.svg>)

Mikael Häggström cites C. Ferrie and S. Kaiser’s “Neural Networks for Babies” (2019) as a reference for this illustration of inference.

`inference-original.svg` → `inference.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Latent diffusion

Shi and colleagues compare approaches to diffusion in latent space.

*Comparison of VAE-based latent diffusion models and SVG*

**Minglei Shi, Haolin Wang, Wenzhao Zheng, Ziyang Yuan, Xiaoshi Wu, Xintao Wang, Pengfei Wan, Jie Zhou, Jiwen Lu**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2510.15301v1>) · [Original PNG](<https://arxiv.org/html/2510.15301v1/teaser3.png>) · [Paper version and license](<https://arxiv.org/abs/2510.15301v1>)

In Figure 1 of “Latent Diffusion Model without Variational Autoencoder”, panel a places diffusion between a variational autoencoder’s encoding and decoding stages. The other panels show architectural variants and experimental results. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`latent-diffusion-original.png` → `latent-diffusion.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### LoRA and adapters

Mao and colleagues compare LoRA adapters with full fine-tuning.

*Full fine-tuning, LoRA and its variants*

**Yuren Mao, Yuhang Ge, Yijiang Fan, Wenyi Xu, Yu Mi, Zhonghao Hu, Yunjun Gao**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2407.11046v1>) · [Original PNG](<https://arxiv.org/html/2407.11046v1/lora.png>) · [Paper version and license](<https://arxiv.org/abs/2407.11046v1>)

Figure 2 of “A Survey on LoRA of Large Language Models” shows the LoRA adapter in panel b alongside full fine-tuning and two LoRA variants. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`lora-original.png` → `lora.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Mixture of experts (MoE)

A Mixtral router selects two of eight experts for each token.

*Mixture of Experts Layer*

**Albert Q. Jiang, Alexandre Sablayrolles, Antoine Roux, Arthur Mensch, Blanche Savary, Chris Bamford, Devendra Singh Chaplot, Diego de las Casas, Emma Bou Hanna, Florian Bressand, Gianna Lengyel, Guillaume Bour, Guillaume Lample, Lélio Renard Lavaud, Lucile Saulnier, Marie-Anne Lachaux, Pierre Stock, Sandeep Subramanian, Sophia Yang, Szymon Antoniak, Teven Le Scao, Théophile Gervet, Thibaut Lavril, Thomas Wang, Timothée Lacroix, William El Sayed**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2401.04088v1>) · [Original PNG](<https://arxiv.org/html/2401.04088v1/images/smoe.png>) · [Paper version and license](<https://arxiv.org/abs/2401.04088v1>)

Figure 1 of “Mixtral of Experts” shows how the router combines the outputs of the selected experts. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`mixture-of-experts-original.png` → `mixture-of-experts.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### MLX

Henriok’s illustration of the Apple M1 processor used by MLX.

*Apple M1* (2020-11-11)

**Henriok**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Apple_M1.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/8/83/Apple_M1.jpg>)

The M1 illustrates the Apple silicon platform on which MLX runs. The image is a hardware illustration. Trademark rights remain with their holders.

`mlx-original.jpg` → `mlx.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Model

One model identifies an image. Another turns text into an image.

*Discriminative vs Generative Neural Networks*

**Lwneal**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Discriminative_vs_Generative_Neural_Networks.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/9/9c/Discriminative_vs_Generative_Neural_Networks.png>)

Lwneal’s own illustration compares a discriminative network for image recognition with a generative network for text-to-image synthesis. The source reports no earlier edits.

`model-original.png` → `model.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Model checkpoints (.ckpt)

How checkpoint writes can overlap with training.

*Synchronous, asynchronous and lazy asynchronous checkpointing*

**Avinash Maurya, Robert Underwood, M. Mustafa Rafique, Franck Cappello, Bogdan Nicolae**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2406.10707v1>) · [Original SVG](<https://arxiv.org/html/2406.10707v1/LLM-ckpt.drawio.svg>) · [Paper version and license](<https://arxiv.org/abs/2406.10707v1>)

Figure 5 of “DataStates-LLM: Lazy Asynchronous Checkpointing for Large Language Models” compares synchronous saves with several forms of asynchronous checkpointing.

`checkpoint-original.svg` → `checkpoint.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Model parameters and size labels

Weights and biases in a two-layer neural network.

*Two layer ann*

**Marshall Strother (Mcstrother)**

[Creative Commons Attribution 3.0 Unported (CC BY 3.0)](<https://creativecommons.org/licenses/by/3.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Two_layer_ann.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/7/7f/Two_layer_ann.svg>)

The SVG credits Marshall Strother (Mcstrother) and cites Ian Nabney’s “Netlab: Algorithms for Pattern Recognition” as its source. The author omitted some arrows for clarity.

`parameters-original.svg` → `parameters.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Model stores, manifests and blobs

How NeurStore organizes tensors in a model archive.

*Tensor-based Storage Engine*

**Siqi Xiang, Sheng Wang, Xiaokui Xiao, Cong Yue, Zhanhao Zhao, Beng Chin Ooi**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2509.03228v2>) · [Original SVG](<https://arxiv.org/html/2509.03228v2/tensor_based_storage_engine_new.svg>) · [Paper version and license](<https://arxiv.org/abs/2509.03228v2>)

Figure 3 of “NeurStore: Efficient In-database Deep Learning Model Management System” shows the authors’ tensor storage design. It illustrates NeurStore, a separate system from Ollama.

`model-stores-original.svg` → `model-stores.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Model weights

An artificial neuron applies a weight to each input.

*Artificial neuron structure*

**Funcs**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Artificial_neuron_structure.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/c/c6/Artificial_neuron_structure.svg>)

Funcs illustrates how a neuron combines weighted inputs.

`model-weights-original.svg` → `model-weights.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Neural networks

Connections between successive layers of a neural network.

*Neural Network*

**QuantuMechaniX8**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Neural_Network.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/1/15/Neural_Network.svg>)

QuantuMechaniX8 illustrates the structure and notation of a layered neural network.

`neural-networks-original.svg` → `neural-networks.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### ONNX

The Korch researchers show a graph of tensor operations in ONNX.

*Primitive graph of a tensor program*

**Muyan Hu, Ashwin Venkatram, Shreyashri Biswas, Balamurugan Marimuthu, Bohan Hou, Gabriele Oliaro, Haojie Wang, Liyan Zheng, Xupeng Miao, Jidong Zhai**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2406.09465v1>) · [Original SVG](<https://arxiv.org/html/2406.09465v1/primitive_graph.svg>) · [Paper version and license](<https://arxiv.org/abs/2406.09465v1>)

Figure 2b of “Optimal Kernel Orchestration for Tensor Programs with Korch” shows a graph of primitive operations. Section 5.1 explains how Korch represents such graphs in ONNX.

`onnx-original.svg` → `onnx.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Project manifests and package metadata

Where control metadata lives inside a Debian package.

*Deb File Structure* (2016-08-22)

**Offnfopt**

[Public domain as listed by Wikimedia Commons (released by the creator)](<https://commons.wikimedia.org/wiki/File:Deb_File_Structure.svg#Licensing>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Deb_File_Structure.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/6/67/Deb_File_Structure.svg>) · [CC0 dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

Offnfopt’s diagram places the control files within a .deb package. Commons lists both a public-domain release and a CC0 dedication.

`manifests-original.svg` → `manifests.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### PyTorch files (.pt and .pth)

The TorchMD-Net authors show how their PyTorch modules fit together.

*The main module in TorchMD-Net*

**Raul P. Pelaez, Guillem Simeon, Raimondas Galvelis, Antonio Mirarchi, Peter Eastman, Stefan Doerr, Philipp Thölke, Thomas E. Markland, Gianni De Fabritiis**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2402.17660v3>) · [Original PNG](<https://arxiv.org/html/2402.17660v3/TMDNet.png>) · [Paper version and license](<https://arxiv.org/abs/2402.17660v3>)

Figure 1 of “TorchMD-Net 2.0: Fast Neural Network Potentials for Molecular Simulations” gives an example of a PyTorch architecture into which saved weights can be loaded.

`pytorch-original.png` → `pytorch.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Quantization

A signal and the error introduced by rounding it to discrete levels.

*Quantization error*

**Gregory Maxwell**

[Creative Commons Attribution 3.0 Unported (CC BY 3.0)](<https://creativecommons.org/licenses/by/3.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Quantization_error.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/b/b8/Quantization_error.png>) · [Xiph.Org source](<https://wiki.xiph.org/File:Dsat_011.png>)

Gregory Maxwell’s example shows the gap between the input signal and its quantized representation. Commons identifies Dsat_011.png on the Xiph.Org wiki as the earlier source.

`quantization-original.png` → `quantization.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Quantization-aware training (QAT)

How EfficientQAT divides quantization-aware training into two stages.

*The overall pipeline of naive QAT and proposed EfficientQAT*

**Mengzhao Chen, Wenqi Shao, Peng Xu, Jiahao Wang, Peng Gao, Kaipeng Zhang, Ping Luo**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2407.11062v3>) · [Original SVG](<https://arxiv.org/html/2407.11062v3/framework.svg>) · [Paper version and license](<https://arxiv.org/abs/2407.11062v3>)

Figure 2 of “EfficientQAT: Efficient Quantization-Aware Training for Large Language Models” compares training with simulated quantization and the two stages of EfficientQAT. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`qat-original.svg` → `qat.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Reading the evidence

A portable write blocker attached to a hard drive.

*Portable forensic tableau* (2010-04-27)

**ErrantX**

[Public domain as listed by Wikimedia Commons (released by the creator)](<https://commons.wikimedia.org/wiki/File:Portable_forensic_tableau.JPG#Licensing>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Portable_forensic_tableau.JPG>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/8/8e/Portable_forensic_tableau.JPG>)

ErrantX photographed a Tableau device that prevents writes to a drive while an examiner collects evidence.

`evidence-original.jpg` → `evidence.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Safetensors

Wang and colleagues compare storage by model file format.

*Cumulative model storage by file format*

**Zirui Wang, Tingfeng Lan, Zhaoyuan Su, Juncheng Yang, Yue Cheng**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2505.06252v3>) · [Original SVG](<https://arxiv.org/html/2505.06252v3/extension_stats_cumulative.svg>) · [Paper version and license](<https://arxiv.org/abs/2505.06252v3>)

Figure 2a of “ZipLLM: Efficient LLM Storage via Model-Aware Synergistic Data Deduplication and Compression” shows the cumulative size of Safetensors and other model formats in the archive studied.

`safetensors-original.svg` → `safetensors.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Source code and Git projects

How common Git commands move changes between repositories and files.

*Git operations* (2013-03)

**Daniel Kinzler**

[Creative Commons Attribution 3.0 Unported (CC BY 3.0)](<https://creativecommons.org/licenses/by/3.0>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Git_operations.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/d/d8/Git_operations.svg>)

Daniel Kinzler illustrates the relationships between local and remote Git operations.

`source-code-original.svg` → `source-code.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Tensors

A three-dimensional array illustrates a tensor with three axes.

*3D array diagram*

**Tropwine**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:3D_array_diagram.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/9/97/3D_array_diagram.svg>)

Tropwine’s diagram shows the individual elements within a three-dimensional tensor.

`tensors-original.svg` → `tensors.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### The KV cache

How sharing keys and values across layers changes the KV cache.

*Schematic of KV cache structures under different attention configurations in a 10-layer transformer*

**William Brandon, Mayank Mishra, Aniruddha Nrusimha, Rameswar Panda, Jonathan Ragan-Kelley**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2405.12981v1>) · [Original SVG](<https://arxiv.org/html/2405.12981v1/cla_layers.svg>) · [Paper version and license](<https://arxiv.org/abs/2405.12981v1>)

Figure 2 of “Reducing Transformer Key-Value Cache Size with Cross-Layer Attention” compares standard and shared caches in a ten-layer Transformer.

`kv-cache-original.svg` → `kv-cache.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Transformers

The Transformer’s encoder and decoder, drawn by dvgodoy.

*Transformer, full architecture*

**dvgodoy**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Transformer,_full_architecture.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/3/34/Transformer%2C_full_architecture.png>) · [Deep learning illustrations](<https://github.com/dvgodoy/dl-visuals/>)

The full architecture diagram also appears in dvgodoy’s collection of deep learning illustrations. Wikimedia Commons hosts the source image.

`transformers-original.png` → `transformers.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

## Models

### CLIP and multimodal projectors

Sammani and Deligiannis show how CLIP pairs a dog with its caption.

*CLIP — visual and textual inputs in a joint embedding space*

**Fawaz Sammani, Nikos Deligiannis**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2410.13016v1>) · [Original PNG](<https://arxiv.org/html/2410.13016v1/demo.png>) · [Paper version and license](<https://arxiv.org/abs/2410.13016v1>)

Figure 1 of “Interpreting and Analyzing CLIP’s Zero-Shot Image Classification via Mutual Knowledge” illustrates the two CLIP encoders. The top panel shows the authors’ analysis of concepts shared by the image and the text. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`clip-original.png` → `clip.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### DeepSeek (model)

The training stages from DeepSeek-V3 Base to DeepSeek-R1.

*Fig. 2. The multistage pipeline of DeepSeek-R1.*

**Daya Guo et al.** · © The Author(s) 2025.

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Figure in Nature](<https://www.nature.com/articles/s41586-025-09422-z/figures/2>) · [Original JPEG](<https://pmc-oa-opendata.s3.amazonaws.com/PMC12443585.1/41586_2025_9422_Fig2_HTML.jpg>) · [Nature article and license](<https://doi.org/10.1038/s41586-025-09422-z>)

Figure 2 of “DeepSeek-R1 incentivizes reasoning in LLMs through reinforcement learning”, Nature (2025). The article’s license covers this figure, which carries no separate credit. PubMed Central published the JPEG. The source reports no earlier edits.

`deepseek-original.jpg` → `deepseek.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Gemma

How Gemma 4 proposes several tokens from one model pass.

*Gemma 4 — autoregressive multi-token prediction*

**Gemma Team**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2607.02770v2>) · [Original PNG](<https://arxiv.org/html/2607.02770v2/mtp_gemma_4.png>) · [Paper version and license](<https://arxiv.org/abs/2607.02770v2>)

Figure 1 of “Gemma 4 Technical Report” shows the main model’s local and global attention layers in gray in the original. The blue component reuses activations and the KV cache to propose multiple tokens. The report credits the Gemma Team collectively and lists the individual authors. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`gemma-original.png` → `gemma.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Llama

Alyami and colleagues illustrate Llama’s decoder layers.

*Decoder-only architecture used in LLAMA models*

**Sarah Masoud Alyami, Nasser A. Alsadhan, Mohamed Maher Ben Ismail** · © 2026 by the authors. Licensee MDPI, Basel, Switzerland.

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Article and license](<https://www.mdpi.com/2076-3417/16/13/6507>) · [Original PNG](<https://mdpi-res.com/d_attachment/applsci/applsci-16-06507/article_deploy/html/images/applsci-16-06507-g005.png>) · [Article DOI](<https://doi.org/10.3390/app16136507>) · [Original LLaMA paper](<https://arxiv.org/abs/2302.13971>)

Figure 5 of “Empathy-Driven Arabic Conversational Chatbot Using a Pre-Trained Transformer Model”, Applied Sciences 16(13), 6507, shows attention, rotary position encoding, normalization and a feed-forward network. The caption cites H. Touvron and colleagues’ “LLaMA: Open and Efficient Foundation Language Models” (reference 44, CC BY 4.0). MDPI published the PNG. The figure cites the original LLaMA paper. No other previous adaptation is identified.

`llama-original.png` → `llama.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Mistral and Mixtral

How Mistral 7B limits attention to a moving window of tokens.

*Sliding Window Attention*

**Albert Q. Jiang, Alexandre Sablayrolles, Arthur Mensch, Chris Bamford, Devendra Singh Chaplot, Diego de las Casas, Florian Bressand, Gianna Lengyel, Guillaume Lample, Lucile Saulnier, Lélio Renard Lavaud, Marie-Anne Lachaux, Pierre Stock, Teven Le Scao, Thibaut Lavril, Thomas Wang, Timothée Lacroix, William El Sayed**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2310.06825v1>) · [Original PNG](<https://arxiv.org/html/2310.06825v1/swa.png>) · [Paper version and license](<https://arxiv.org/abs/2310.06825v1>)

Figure 1 of “Mistral 7B” illustrates the authors’ sliding window attention mechanism.

`mistral-original.png` → `mistral.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Phi

Phi-4-Multimodal connects speech and image encoders to a language model.

*Multimodal architecture for Phi-4-Multimodal*

**Abdelrahman Abouelenin, Atabak Ashfaq, Adam Atkinson, Hany Awadalla, Nguyen Bach, Jianmin Bao, Alon Benhaim, Martin Cai, Vishrav Chaudhary, Congcong Chen, Dong Chen, Dongdong Chen, Junkun Chen, Weizhu Chen, Yen-Chun Chen, Yi-ling Chen, Qi Dai, Xiyang Dai, Ruchao Fan, Mei Gao, Min Gao, Amit Garg, Abhishek Goswami, Junheng Hao, Amr Hendy, Yuxuan Hu, Xin Jin, Mahmoud Khademi, Dongwoo Kim, Young Jin Kim, Gina Lee, Jinyu Li, Yunsheng Li, Chen Liang, Xihui Lin, Zeqi Lin, Mengchen Liu, Yang Liu, Gilsinia Lopez, Chong Luo, Piyush Madan, Vadim Mazalov, Ali Mousavi, Anh Nguyen, Jing Pan, Daniel Perez-Becker, Jacob Platin, Thomas Portet, Kai Qiu, Bo Ren, Liliang Ren, Sambuddha Roy, Ning Shang, Yelong Shen, Saksham Singhal, Subhojit Som, Xia Song, Tetyana Sych, Praneetha Vaddamanu, Shuohang Wang, Yiming Wang, Zhenghao Wang, Haibin Wu, Haoran Xu, Weijian Xu, Yifan Yang, Ziyi Yang, Donghan Yu, Ishmam Zabir, Jianwen Zhang, Li Lyna Zhang, Yunan Zhang, Xiren Zhou**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2503.01743v1>) · [Original SVG](<https://arxiv.org/html/2503.01743v1/phi-o.svg>) · [Paper version and license](<https://arxiv.org/abs/2503.01743v1>)

Figure 1 of “Phi-4-Mini Technical Report: Compact yet Powerful Multimodal Language Models via Mixture-of-LoRAs” shows the architecture of the Phi-4-Multimodal variant. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`phi-original.svg` → `phi.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Qwen

Qwen3-Omni’s Thinker and Talker process images, sound and text.

*Overview of Qwen3-Omni*

**Jin Xu, Zhifang Guo, Hangrui Hu, Yunfei Chu, Xiong Wang, Jinzheng He, Yuxuan Wang, Xian Shi, Ting He, Xinfa Zhu, Yuanjun Lv, Yongqi Wang, Dake Guo, He Wang, Linhan Ma, Pei Zhang, Xinyu Zhang, Hongkun Hao, Zishan Guo, Baosong Yang, Bin Zhang, Ziyang Ma, Xipin Wei, Shuai Bai, Keqin Chen, Xuejing Liu, Peng Wang, Mingkun Yang, Dayiheng Liu, Xingzhang Ren, Bo Zheng, Rui Men, Fan Zhou, Bowen Yu, Jianxin Yang, Le Yu, Jingren Zhou, Junyang Lin**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2509.17765v1>) · [Original PNG](<https://arxiv.org/html/2509.17765v1/figures/overview.png>) · [Paper version and license](<https://arxiv.org/abs/2509.17765v1>)

Figure 2 of “Qwen3-Omni Technical Report” shows visual and audio inputs, text generation and speech synthesis. The Qwen logo identifies the model in the diagram. Trademark rights remain with their holders. The license covers the paper and figure. The models have their own terms. The source reports no earlier edits.

`qwen-original.png` → `qwen.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Stable Diffusion and SDXL

SDXL generates an image and refines it at high resolution.

*SDXL — visualization of the two-stage pipeline*

**Dustin Podell, Zion English, Kyle Lacey, Andreas Blattmann, Tim Dockhorn, Jonas Müller, Joe Penna, Robin Rombach**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2307.01952v1>) · [Original JPEG](<https://arxiv.org/html/2307.01952v1/img/sdxl_pipeline.jpg>) · [Paper version and license](<https://arxiv.org/abs/2307.01952v1>)

Figure 1 of “SDXL: Improving Latent Diffusion Models for High-Resolution Image Synthesis” shows the two stages of the SDXL pipeline. The license covers the paper and figure. The models have their own terms. The authors published this right-hand panel as a separate image.

`stable-diffusion-original.jpg` → `stable-diffusion.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

## People

### Aidan N. Gomez

Aidan N. Gomez on stage at Collision, Toronto, 2023.

*Aidan Gomez at Collision 2023* (2023-06-29)

**Piaras Ó Mídheach / Collision via Sportsfile** · © SPORTSFILE

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Aidan_Gomez_at_Collision_2023.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/e/e3/Aidan_Gomez_at_Collision_2023.jpg>) · [Collision on Flickr](<https://www.flickr.com/photos/collisionconf/53011174702/>)

The photograph shows Cohere co-founder and CEO Aidan Gomez on 29 June 2023. Commons verified the Flickr source’s CC BY 2.0 license. The subject retains his personality rights. The source reports no earlier edits.

`aidan-gomez-original.jpg` → `aidan-gomez.png` · AI-assisted portrait in grayscale newspaper pixel art with ordered dithering, square crop.

### Alan Turing

Bilby’s diagram of Turing’s imitation game.

*Turing Test version 2* (2008-03-25)

**Bilby**

[Public domain as listed by Wikimedia Commons (released by the creator)](<https://commons.wikimedia.org/wiki/Template:PD-self>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Turing_Test_version_2.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/b/bd/Turing_Test_version_2.png>)

In Alan Turing’s “Computing Machinery and Intelligence”, the interrogator C must distinguish A from B by evaluating their replies. Bilby drew the diagram and released it into the public domain on Wikimedia Commons. The source reports no earlier edits.

`alan-turing-original.png` → `alan-turing.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Alex Krizhevsky

Daniel Voigt Godoy’s diagram of AlexNet, co-developed by Krizhevsky.

*AlexNet architecture*

**Daniel Voigt Godoy**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:AlexNet_architecture.png>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/1/1d/AlexNet_architecture.png>) · [Deep learning illustrations](<https://github.com/dvgodoy/dl-visuals/>)

Alex Krizhevsky, Ilya Sutskever and Geoffrey Hinton developed AlexNet. Godoy published this illustration of their network in his deep learning graphics collection. Wikimedia Commons hosts a copy. The source reports no earlier edits.

`alex-krizhevsky-original.png` → `alex-krizhevsky.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Fei-Fei Li

Fei-Fei Li at AI for Good, 2017.

*AI for GOOD Global Summit* (2017-06-08) · Commons title *Fei-Fei Li at AI for Good 2017*

**ITU Pictures** · © ITU/R.Farrell

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons crop and license](<https://commons.wikimedia.org/wiki/File:Fei-Fei_Li_at_AI_for_Good_2017.jpg>) · [ITU Pictures on Flickr](<https://www.flickr.com/photos/itupictures/35011409612/>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/c/c7/Fei-Fei_Li_at_AI_for_Good_2017.jpg>)

The Commons source includes the crop by AT dated 21 May 2021. Its Flickr license was reviewed by Leoboudv on 3 June 2018.

`fei-original.jpg` → `fei.png` · AI-assisted pixel-art adaptation, square crop, grayscale conversion, ordered dithering and background simplification for Filegnos.

### Geoffrey Hinton

Geoffrey Hinton at Collision, Toronto, 2023.

*RCZ_1307* (2023-06-28) · Commons title *Geoffrey Hinton - Collision 2023 - Centre Stage RCZ 1307 (cropped)*

**Ramsey Cardy / Collision via Sportsfile** · ©SPORTSFILE

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons file and license](<https://commons.wikimedia.org/wiki/File:Geoffrey_Hinton_-_Collision_2023_-_Centre_Stage_RCZ_1307_(cropped).jpg>) · [Collision on Flickr](<https://www.flickr.com/photos/collisionconf/53008235332/>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/0/09/Geoffrey_Hinton_-_Collision_2023_-_Centre_Stage_RCZ_1307_%28cropped%29.jpg>)

The Commons source was cropped by PascalHD in 2023, then rotated and recropped by WikiPedant in 2024.

`hinton-original.jpg` → `hinton.png` · AI-assisted pixel-art adaptation, square crop, grayscale conversion, ordered dithering and background simplification for Filegnos.

### Georgi Gerganov

Ando and colleagues map inference in Gerganov’s llama.cpp.

*Overview of the LLM inference architecture, based on the llama.cpp framework*

**Takuto Ando, Yu Eto, Ayumu Takeuchi, Yasuhiko Nakashima**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2512.00335v1>) · [Original SVG](<https://arxiv.org/html/2512.00335v1/llama_arch.svg>) · [Paper version and license](<https://arxiv.org/abs/2512.00335v1>)

Georgi Gerganov started llama.cpp. Figure 4 of “Efficient Kernel Mapping and Comprehensive System Evaluation of LLM Acceleration on a CGLA” illustrates the framework and the authors’ proposed division of work for IMAX. It illustrates Gerganov’s work in place of a portrait.

`georgi-gerganov-original.svg` → `georgi-gerganov.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### Ilya Sutskever

Ilya Sutskever at a Stanford panel, September 2014.

*Democratizing Deep Learning with Nervana and Google Brain (15105407149) (cropped)* (2014-09-16)

**Steve Jurvetson**

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Democratizing_Deep_Learning_with_Nervana_and_Google_Brain_%2815105407149%29_%28cropped%29.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/1/15/Democratizing_Deep_Learning_with_Nervana_and_Google_Brain_%2815105407149%29_%28cropped%29.jpg>) · [Steve Jurvetson on Flickr](<https://www.flickr.com/photos/jurvetson/15105407149/>) · [Uncropped photograph](<https://commons.wikimedia.org/wiki/File:Democratizing_Deep_Learning_with_Nervana_and_Google_Brain_%2815105407149%29.jpg>)

Steve Jurvetson photographed the panel on 16 September 2014. The subject retains his personality rights. Maxeto0910 used CropTool on Commons in 2025 to crop Jurvetson’s Flickr photograph 15105407149.

`ilya-sutskever-original.jpg` → `ilya-sutskever.png` · AI-assisted portrait in grayscale newspaper pixel art with ordered dithering, square crop.

### John McCarthy

John McCarthy discussing LISP at Stanford, 2006.

*Professor "Uncle John" McCarthy discusses LISP* (2006-05-13) · Commons title *John McCarthy (computer scientist) Stanford 2006 (272020300)*

**null0 / Roland Dobbins**

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons file and license](<https://commons.wikimedia.org/wiki/File:John_McCarthy_(computer_scientist)_Stanford_2006_(272020300).jpg>) · [null0 on Flickr](<https://www.flickr.com/photos/null0/272020300/>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/3/36/John_McCarthy_%28computer_scientist%29_Stanford_2006_%28272020300%29.jpg>)

FlickreviewR 2 verified the Flickr license on Commons on 27 January 2018. The archived source is unchanged.

`mccarthy-original.jpg` → `mccarthy.png` · AI-assisted pixel-art adaptation, square crop, grayscale conversion, ordered dithering and background simplification for Filegnos.

### Nick Frosst

Mazzia and colleagues illustrate a later variant of capsule networks.

*Figure 4. Prediction between capsule layers in Efficient-CapsNet*

**Vittorio Mazzia, Francesco Salvetti, Marcello Chiaberge** · © The Author(s) 2021.

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Figure on PubMed Central](<https://pmc.ncbi.nlm.nih.gov/articles/PMC8290018/#Fig4>) · [Original JPEG](<https://pmc-oa-opendata.s3.amazonaws.com/PMC8290018.1/41598_2021_93977_Fig4_HTML.jpg>) · [Scientific Reports article and license](<https://doi.org/10.1038/s41598-021-93977-0>)

This diagram relates to Nick Frosst’s research on how capsules predict part-to-whole relationships. Figure 4 of “Efficient-CapsNet: capsule network with self-attention routing”, Scientific Reports (2021), shows a later self-attention method that differs from the original 2017 algorithm. The title is descriptive. The paper’s license covers this figure, which carries no separate credit. PubMed Central published the JPEG. The source reports no earlier edits.

`nick-frosst-original.jpg` → `nick-frosst.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Salvatore Sanfilippo

Salvatore Sanfilippo speaking in 2015.

*Salvatore Sanfilippo* (2015-07-02)

**dotconferences**

[Creative Commons Attribution 3.0 Unported (CC BY 3.0)](<https://creativecommons.org/licenses/by/3.0/>)

[Wikimedia Commons still and license](<https://commons.wikimedia.org/wiki/File:Salvatore_Sanfilippo.png>) · [Source conference video](<https://www.youtube.com/watch?v=GRuFG7QVvCY>) · [Original PNG](<https://upload.wikimedia.org/wikipedia/commons/d/d5/Salvatore_Sanfilippo.png>)

Commons published this PNG as a still from the conference video. Only the still was acquired. Yann reviewed its CC BY 3.0 license on 24 September 2025.

`sanfilippo-original.png` → `sanfilippo.png` · AI-assisted pixel-art adaptation, square crop, grayscale conversion, ordered dithering and background simplification for Filegnos.

### Yann LeCun

Yann LeCun at EPFL, 2018.

*By Yann LeCun, VP & Chief AI Scientist, Facebook* (2018-10-05) · Album *Self-supervised learning: could machines learn like humans?*

**EPFL - Alain Herzog**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[EPFL image and CC0 declaration](<https://mediatheque.epfl.ch/en/media/d871a5f3-78b5-48dd-8a2a-91529d546495/>) · [EPFL source image](<https://mediatheque.epfl.ch/media/filer_public/64/7f/647f4e92-c4eb-428f-b2db-ed75dd245282/0c0b4urw63r3rntqlq4b_img_7801_dxo.jpg>)

EPFL names Alain Herzog in the copyright field and explicitly declares a CC0 Licence for the image. This credit documents its history. CC0 does not require attribution. No edits were made to the acquired source file.

`lecun-original.jpg` → `lecun.png` · AI-assisted pixel-art adaptation, square crop, grayscale conversion, ordered dithering and background simplification for Filegnos.

### Yoshua Bengio

Yoshua Bengio in Berlin, 2026.

*Yoshua Bengio at Berlin Science Week 2026* (2026-11-06)

**Emilie Mennesson**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons image and CC0 declaration](<https://commons.wikimedia.org/wiki/File:Yoshua_Bengio_at_Berlin_Science_Week_2026.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/8/85/Yoshua_Bengio_at_Berlin_Science_Week_2026.jpg>)

The Commons description calls the event Berlin Science Week. The source field calls it Berlin Digital Summit in November 2026. The record leaves that discrepancy unresolved. The file was uploaded on 8 December 2026. No edits were made to the acquired source file.

`bengio-original.jpg` → `bengio.png` · AI-assisted pixel-art adaptation, square crop, grayscale conversion, ordered dithering and background simplification for Filegnos.

## Organizations

### AI labs and model developers

Cohere’s Aidan Gomez meets Oliver Dowden at Bletchley Park, 2023.

*Deputy Prime Minister Oliver Dowden attends AI Summit* (2023-11-01)

**Ben Dance / No 10 Downing Street, UK Government** · Crown copyright. Licensed under the Open Government Licence

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Deputy_Prime_Minister_Oliver_Dowden_attends_AI_Summit_%2853302457008%29.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/b/b7/Deputy_Prime_Minister_Oliver_Dowden_attends_AI_Summit_%2853302457008%29.jpg>) · [UK Government on Flickr](<https://www.flickr.com/photos/192333790@N05/53302457008/>) · [Open Government Licence v3.0](<https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/>)

Aidan Gomez, on the left, met UK Deputy Prime Minister Oliver Dowden at the AI Safety Summit on 1 November 2023. Ben Dance photographed the meeting for No 10 Downing Street. Commons confirmed the Flickr release under CC BY 2.0 and also lists the Open Government Licence v3.0. The subjects retain their personality rights. The photograph was transferred from the UK Government Flickr account to Commons.

`index-original.jpg` → `organizations.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Alibaba

Alibaba’s Qwen3-Omni team illustrates the model’s inputs and outputs.

*Qwen3-Omni and its multimodal capabilities*

**Jin Xu, Zhifang Guo, Hangrui Hu, Yunfei Chu, Xiong Wang, Jinzheng He, Yuxuan Wang, Xian Shi, Ting He, Xinfa Zhu, Yuanjun Lv, Yongqi Wang, Dake Guo, He Wang, Linhan Ma, Pei Zhang, Xinyu Zhang, Hongkun Hao, Zishan Guo, Baosong Yang, Bin Zhang, Ziyang Ma, Xipin Wei, Shuai Bai, Keqin Chen, Xuejing Liu, Peng Wang, Mingkun Yang, Dayiheng Liu, Xingzhang Ren, Bo Zheng, Rui Men, Fan Zhou, Bowen Yu, Jianxin Yang, Le Yu, Jingren Zhou, Junyang Lin**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2509.17765v1>) · [Original PNG](<https://arxiv.org/html/2509.17765v1/q3o.png>) · [Paper version and license](<https://arxiv.org/abs/2509.17765v1>)

Figure 1 of “Qwen3-Omni Technical Report” illustrates the modalities supported by a model developed by Alibaba’s research teams.

`alibaba-original.png` → `alibaba.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Cohere

Cohere’s logo, designed by Pentagram Design.

*Cohere logo*

**Pentagram Design**

[Public domain as listed by Wikimedia Commons (simple text and shapes, PD-textlogo)](<https://commons.wikimedia.org/wiki/Template:PD-textlogo>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Cohere_logo.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/0/0c/Cohere_logo.svg>) · [Cohere](<https://cohere.com/>)

Commons classifies the logo as public domain because it consists of simple text and shapes (PD-textlogo). The image identifies Cohere. Trademark rights remain with their holders. The logo came from Cohere’s website via English Wikipedia. No previous graphic changes were reported.

`cohere-original.svg` → `cohere.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

### DeepSeek (organization)

DeepSeek’s researchers track accuracy and output length during training.

*Fig. 1. Accuracy and output length of DeepSeek-R1-Zero throughout the training process.*

**Daya Guo et al.** · © The Author(s) 2025.

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Figure in Nature](<https://www.nature.com/articles/s41586-025-09422-z/figures/1>) · [Original JPEG](<https://pmc-oa-opendata.s3.amazonaws.com/PMC12443585.1/41586_2025_9422_Fig1_HTML.jpg>) · [Nature article and license](<https://doi.org/10.1038/s41586-025-09422-z>)

Figure 1 of “DeepSeek-R1 incentivizes reasoning in LLMs through reinforcement learning”, Nature (2025), tracks DeepSeek-R1-Zero throughout training. The article’s license covers this figure, which carries no separate credit. PubMed Central published the JPEG. The source reports no earlier edits.

`deepseek-original.jpg` → `deepseek-org.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Mistral AI

Mistral AI’s 2025 symbol, vectorized by Pantarch.

*Mistral AI logo (2025–)* (2025-02-07)

**Mistral AI (original), Pantarch (vector version)**

[Public domain as listed by Wikimedia Commons (simple design, PD-simple)](<https://commons.wikimedia.org/wiki/Template:PD-simple>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Mistral_AI_logo_%282025%E2%80%93%29.svg>) · [Original SVG](<https://upload.wikimedia.org/wikipedia/commons/e/e6/Mistral_AI_logo_%282025%E2%80%93%29.svg>) · [Mistral AI](<https://mistral.ai/en>)

This symbol identifies the company behind Mistral and Mixtral. Commons cites simplicity of the design or lettering (PD-simple) as the reason for public-domain status. Trademark rights remain with their holders. Pantarch created this vector version from the mark published by Mistral AI.

`mistral-ai-original.svg` → `mistral-ai.png` · SVG rasterized for terminal display and rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resizing preserves the original aspect ratio.

## Tools

### ComfyUI

Xu and colleagues show a ComfyUI workflow written as code.

*An example of SFT data* (2025-06-11)

**Zhenran Xu, Yiyu Wang, Xue Yang, Longyue Wang, Weihua Luo, Kaifu Zhang, Baotian Hu, Min Zhang**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2506.09790v1>) · [Original PNG](<https://arxiv.org/html/2506.09790v1/sft_data.png>) · [Paper version and license](<https://arxiv.org/abs/2506.09790v1>)

Figure 2 of “ComfyUI-R1: Exploring Reasoning Models for Workflow Generation” presents a supervised training example with the workflow expressed in code. This is a teaching diagram. The source lists no separate figure credit. The source reports no earlier edits.

`comfyui-original.png` → `comfyui.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Fooocus

Podell and colleagues compare image preferences for SDXL and earlier models.

*Comparing user preferences between SDXL and Stable Diffusion 1.5 & 2.1* (2023-07-04)

**Dustin Podell, Zion English, Kyle Lacey, Andreas Blattmann, Tim Dockhorn, Jonas Müller, Joe Penna, Robin Rombach**

[Creative Commons Attribution 4.0 International (CC BY 4.0)](<https://creativecommons.org/licenses/by/4.0/>)

[Paper on arXiv](<https://arxiv.org/html/2307.01952v1>) · [Original JPEG](<https://arxiv.org/html/2307.01952v1/img/sd-xl-vs.jpg>) · [Paper version and license](<https://arxiv.org/abs/2307.01952v1>)

Figure 1 of “SDXL: Improving Latent Diffusion Models for High-Resolution Image Synthesis” compares preferences for images from SDXL Base, SDXL with Refiner and Stable Diffusion 1.5 and 2.1. Fooocus uses SDXL. The study evaluates the models and contains no direct test of Fooocus. The paper lists no separate figure credit. The authors published this left-hand panel separately. No earlier edits were reported.

`fooocus-original.jpg` → `fooocus.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### Hugging Face Diffusers

Jernej Furman’s photograph of the Hugging Face site.

*Homepage of HUGGING FACE Website magnified on logo with magnifying glass (53146954891)*

**Jernej Furman (focusonmore.com)**

[Creative Commons Attribution 2.0 Generic (CC BY 2.0)](<https://creativecommons.org/licenses/by/2.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Homepage_of_HUGGING_FACE_Website_magnified_on_logo_with_magnifying_glass_(53146954891).jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/1/11/Homepage_of_HUGGING_FACE_Website_magnified_on_logo_with_magnifying_glass_%2853146954891%29.jpg>) · [Jernej Furman on Flickr](<https://www.flickr.com/photos/91261194@N06/53146954891/>)

Hugging Face develops the Diffusers Python library. The photograph shows the organization’s website. FlickreviewR confirmed the Flickr source’s CC BY 2.0 license on 18 September 2023. Trademark rights remain with their holders.

`diffusers-original.jpg` → `diffusers.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.

### LM Studio

Henriok’s Apple M2 illustration shows memory modules on the right.

*Apple M2*

**Henriok**

[CC0 1.0 Universal Public Domain Dedication](<https://creativecommons.org/publicdomain/zero/1.0/>)

[Wikimedia Commons record](<https://commons.wikimedia.org/wiki/File:Apple_M2.jpg>) · [Original JPEG](<https://upload.wikimedia.org/wikipedia/commons/8/8a/Apple_M2.jpg>) · [iFixit guide](<https://www.ifixit.com/Guide/Macbook+Air+(M2+2022)+Logic+Board+and+Chip+Identification/151816>)

The drawing illustrates the memory into which LM Studio can load an MLX model on Apple silicon. Henriok credits the iFixit M2 MacBook Air guide as inspiration. Trademark rights remain with their holders.

`lm-studio-original.jpg` → `lm-studio.png` · Graphic rendered on neutral paper in 16 levels of gray with 4×4 ordered dithering. Resized for terminal display while preserving the original aspect ratio.
