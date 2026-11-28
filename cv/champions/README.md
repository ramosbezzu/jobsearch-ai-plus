# Champion CVs

Put your **champion CVs** here: one finished, ATS-checked CV per sector of the battalion
(`config/plus.json`, key `sectors.<id>.cv_pdf` and `cv_source`). The battalion attaches the
champion PDF unchanged; only the cover letter is tailored per job.

```
cv/champions/
  CV_Dev_PT.tex   CV_Dev_PT.pdf       # sector dev-ptbr
  CV_Dev_EN.tex   CV_Dev_EN.pdf       # sector dev-en
  CV_Suporte_PT.tex CV_Suporte_PT.pdf # sector suporte-ptbr
  CV_Support_EN.tex CV_Support_EN.pdf # sector support-en
```

Compile each source with `lualatex` and keep the PDF next to it. Everything here except this
README is gitignored on purpose: a CV is personal data. See the main README, section
"Configure the profile".
